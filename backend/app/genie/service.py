"""Authenticate first, claim durable memory, run bounded agent, persist before reply."""
import asyncio
import logging
from fastapi import HTTPException

from app.genie import repository
from app.genie.contracts import ChatResponse
from app.genie.engine import Turn, noop
from app.genie.gemini import Gemini
from app.genie.mcp_client import connect_mcp
from app.genie.settings import get_genie_settings

logger = logging.getLogger(__name__)

async def chat(user_id, token, profile, request, emit=noop):
    config = get_genie_settings()
    # No Gemini key needed for previous phases or GET history. Chat fails safely.
    if not config.GEMINI_API_KEY.get_secret_value():
        raise HTTPException(503, "Set GEMINI_API_KEY in backend/.env before using Genie.")
    # Ensure a lease is longer than the full turn timeout; avoid accidental overlap.
    lease_seconds = max(config.GENIE_LEASE_SECONDS, config.GENIE_TURN_TIMEOUT_SECONDS + 45)
    claim_ = await asyncio.to_thread(repository.claim, user_id, lease_seconds)
    memory = claim_.memory.model_copy(deep=True)
    memory.pending = None
    try:
        async with asyncio.timeout(config.GENIE_TURN_TIMEOUT_SECONDS):
            async with connect_mcp(config.GENIE_MCP_URL, token) as remote:
                model = Gemini(config.GEMINI_API_KEY.get_secret_value(), config.GEMINI_MODEL)
                turn = Turn(claim_.conversation_id, claim_.memory, request, profile, remote, model,
                            max_steps=config.GENIE_MAX_STEPS, emit=emit)
                response = await turn.run_graph()
                memory = turn.memory
    except asyncio.CancelledError:
        # Fail closed; the earlier claim already erased the durable approval.
        # Shield release from request cancellation. A crashed worker's lease expires.
        await asyncio.shield(asyncio.to_thread(repository.finish, user_id, claim_.lease_token, memory))
        raise
    except TimeoutError:
        response = ChatResponse(conversation_id=claim_.conversation_id, status="error",
                                reply="Genie timed out. Approval has been cleared. Check the current cart and orders before retrying.")
    except Exception as exc:
        # Do not log request text, credentials, raw Gemini output, or exception payloads.
        logger.warning("Genie turn unavailable (%s)", type(exc).__name__)
        response = ChatResponse(conversation_id=claim_.conversation_id, status="error",
                                reply="Genie could not complete this turn. Check MCP, Gemini and LangGraph configuration. Any approval has been cleared; check your cart and orders before retrying.")
    committed = await asyncio.to_thread(repository.finish, user_id, claim_.lease_token, memory)
    if not committed:
        raise HTTPException(409, "Conversation lease expired. Check cart and orders before retrying.")
    return response
