"""Genie API contracts and bounded persisted conversation state."""
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=2000)
    # UI can bind an explicit approval click to the displayed preview.
    confirmation_id: UUID | None = None

class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str

class Memory(BaseModel):
    messages: list[Message] = Field(default_factory=list)
    observations: list[dict] = Field(default_factory=list)
    pending: dict | None = None
    last_order_id: str | None = None

class ToolTrace(BaseModel):
    name: str
    status: Literal["success", "error", "blocked"]
    duration_ms: int = 0
    result: dict | None = None

class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    model_calls: int = 0

class ChatResponse(BaseModel):
    conversation_id: UUID
    reply: str
    status: Literal["reply", "awaiting_confirmation", "order_placed", "cancelled", "error"]
    pending_preview: dict | None = None
    order: dict | None = None
    cart: dict | None = None
    tool_calls: list[ToolTrace] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)
    latency_ms: int = 0

class ConversationResponse(BaseModel):
    conversation_id: UUID | None
    messages: list[Message] = Field(default_factory=list)
    pending_preview: dict | None = None
    last_order_id: str | None = None
    busy: bool = False
