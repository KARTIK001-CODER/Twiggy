from datetime import datetime
from typing import Any, Literal, Optional
import uuid

from pydantic import BaseModel, Field


class AgentEvent(BaseModel):
    """Streaming-ready event emitted during Genie execution."""

    type: Literal[
        "status",
        "tool_call",
        "tool_result",
        "clarification_required",
        "order_preview_data",
        "approval_required",
        "assistant_message",
        "error",
    ]
    data: dict[str, Any] = Field(default_factory=dict)


class CreateSessionRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=255)


class SessionResponse(BaseModel):
    id: uuid.UUID
    title: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ChatMessageResponse(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    created_at: datetime


class AgentChatRequest(BaseModel):
    session_id: Optional[uuid.UUID] = None
    message: str = Field(min_length=1, max_length=4000)


class PendingConfirmationInfo(BaseModel):
    confirmation_id: str
    total_inr: int
    requires_high_value_confirmation: bool
    high_value_approved: bool = False
    expires_at: str


class AgentChatResponse(BaseModel):
    session_id: uuid.UUID
    reply: str
    status: Literal[
        "completed",
        "clarification_required",
        "awaiting_approval",
        "awaiting_high_value_approval",
        "error",
    ]
    pending_confirmation: Optional[PendingConfirmationInfo] = None
    events: list[AgentEvent] = Field(default_factory=list)
