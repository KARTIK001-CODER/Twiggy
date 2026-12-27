from typing import Any, Optional, TypedDict
import uuid


class AgentState(TypedDict, total=False):
    user_id: uuid.UUID
    user_profile: dict[str, Any]
    session_id: uuid.UUID
    user_message: str
    history: list[dict[str, Any]]
    pending_confirmation: Optional[dict[str, Any]]
    intent: str
    needs_clarification: bool
    clarification_question: Optional[str]
    approval_action: str  # "none" | "approve_standard" | "approve_high_value" | "need_high_value" | "reject_ambiguous"
    planned_tool_calls: list[dict[str, Any]]
    tool_results: list[dict[str, Any]]
    turn_messages: list[dict[str, Any]]
    hop_count: int
    reply: str
    status: str
    events: list[dict[str, Any]]
    error: Optional[str]
