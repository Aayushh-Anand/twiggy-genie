"""Authenticated Genie chat, visible SSE tool events and persisted history."""
import asyncio
import json
from dataclasses import dataclass
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.database import SessionLocal
from app.genie import repository, service
from app.genie.contracts import ChatRequest, ChatResponse, ConversationResponse
from app.genie.settings import get_genie_settings
from app.mcp.bridge import active_user, normalized_allergens

router = APIRouter(prefix="/api/genie", tags=["Genie"])
security = HTTPBearer(auto_error=False)

@dataclass(frozen=True)
class Principal:
    user_id: UUID
    token: str
    profile: dict

def principal(credentials: HTTPAuthorizationCredentials | None = Depends(security)):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(401, "Bearer token required", headers={"WWW-Authenticate": "Bearer"})
    with SessionLocal() as db:
        user = active_user(db, credentials.credentials)
        # Validate supported profile allergens up-front; unsupported labels fail closed.
        allergens = normalized_allergens(user.allergens or [])
        return Principal(user.id, credentials.credentials, {
            "city": user.city, "diet": user.diet, "allergens": allergens,
            "default_budget": user.default_budget,
        })

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, user: Principal = Depends(principal)):
    return await service.chat(user.user_id, user.token, user.profile, request)

@router.get("/conversation", response_model=ConversationResponse)
def conversation(user: Principal = Depends(principal)):
    return repository.read(user.user_id)

@router.delete("/conversation", response_model=ConversationResponse)
def reset_conversation(user: Principal = Depends(principal)):
    config = get_genie_settings()
    return repository.reset(user.user_id, max(config.GENIE_LEASE_SECONDS, config.GENIE_TURN_TIMEOUT_SECONDS + 45))

def sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"

@router.post("/chat/stream")
async def stream(request: ChatRequest, user: Principal = Depends(principal)):
    # Authentication happens prior to returning HTTP 200. Subsequent operational
    # errors are typed SSE events because stream response headers are already sent.
    async def generate():
        queue = asyncio.Queue()
        async def emit(event, data):
            await queue.put((event, data))
        async def worker():
            try:
                response = await service.chat(user.user_id, user.token, user.profile, request, emit)
                await queue.put(("final", response.model_dump(mode="json")))
            except HTTPException as exc:
                await queue.put(("error", {"status": exc.status_code, "message": str(exc.detail)}))
            except Exception:
                await queue.put(("error", {"status": 500, "message": "Genie is unavailable."}))
            finally:
                await queue.put((None, None))
        task = asyncio.create_task(worker())
        try:
            yield sse("start", {"message": "Processing request"})
            while True:
                try:
                    event, data = await asyncio.wait_for(queue.get(), timeout=10)
                except TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                if event is None:
                    break
                yield sse(event, data)
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-store", "X-Accel-Buffering": "no"})
