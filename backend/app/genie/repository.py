"""PostgreSQL persistence, per-user lease and fail-closed approval handling."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select, update, or_, func
from sqlalchemy.dialects.postgresql import insert

from app.core.database import SessionLocal
from app.genie.contracts import ConversationResponse, Memory
from app.genie.guard import valid_preview
from app.models.genie import AgentConversation

@dataclass
class Claim:
    conversation_id: UUID
    lease_token: UUID
    memory: Memory

def claim(user_id, lease_seconds):
    """Acquire without holding a connection during Gemini/MCP network calls."""
    token = uuid4()
    model = AgentConversation
    with SessionLocal() as db:
        with db.begin():
            db.execute(insert(model).values(user_id=user_id, id=uuid4(), state={})
                       .on_conflict_do_nothing(index_elements=[model.user_id]))
            # A concurrent request cannot acquire the same live lease.
            result = db.execute(update(model)
                .where(model.user_id == user_id,
                       or_(model.lease_token.is_(None), model.lease_until <= func.now()))
                .values(lease_token=token, lease_until=func.now() + timedelta(seconds=lease_seconds),
                        updated_at=func.now())
                .returning(model.id, model.state)).first()
            if result is None:
                raise HTTPException(409, "Another Genie request is in progress. Try again shortly.")
            memory = Memory.model_validate(deepcopy(result.state))
            # Consume/disarm the stored preview BEFORE any network/tool side effect.
            # A crash, disconnect, retry or abandoned lease cannot re-arm it.
            persisted = memory.model_copy(deep=True)
            persisted.pending = None
            db.execute(update(model).where(model.user_id == user_id, model.lease_token == token)
                       .values(state=persisted.model_dump(mode="json")))
            return Claim(result.id, token, memory)

def finish(user_id, token, memory):
    model = AgentConversation
    with SessionLocal() as db:
        with db.begin():
            result = db.execute(update(model)
                .where(model.user_id == user_id, model.lease_token == token, model.lease_until > func.now())
                .values(state=memory.model_dump(mode="json"), lease_token=None, lease_until=None,
                        updated_at=func.now()))
            return result.rowcount == 1

def read(user_id):
    model = AgentConversation
    with SessionLocal() as db:
        row = db.get(model, user_id)
        if row is None:
            return ConversationResponse(conversation_id=None)
        memory = Memory.model_validate(row.state)
        busy = bool(row.lease_token and row.lease_until and row.lease_until > datetime.now(timezone.utc))
        pending = memory.pending if memory.pending and valid_preview(memory.pending) and not busy else None
        return ConversationResponse(conversation_id=row.id, messages=memory.messages,
                                    pending_preview=pending, last_order_id=memory.last_order_id, busy=busy)

def reset(user_id, lease_seconds):
    claim_ = claim(user_id, lease_seconds)
    if not finish(user_id, claim_.lease_token, Memory()):
        raise HTTPException(409, "Conversation lease expired. Please retry.")
    # This never clears the real cart or orders.
    return ConversationResponse(conversation_id=claim_.conversation_id)
