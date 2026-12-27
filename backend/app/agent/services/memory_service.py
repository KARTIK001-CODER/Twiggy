from typing import Any, Optional
import uuid

from sqlalchemy.orm import Session

from app.agent.services.conversation_service import ConversationService
from app.models.user import User


class MemoryService:
    """Loads user profile, conversation history, and pending order confirmation state."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.conversations = ConversationService(db)

    def load_context(
        self, user: User, session_id: uuid.UUID
    ) -> tuple[dict[str, Any], list[dict[str, Any]], Optional[dict[str, Any]]]:
        profile_dict: dict[str, Any] = {
            "diet_preference": user.profile.diet_preference if user.profile else None,
            "allergens": list(user.profile.allergens or []) if user.profile else [],
            "default_city": user.profile.default_city if user.profile else None,
            "default_budget_inr": user.profile.default_budget_inr if user.profile else None,
        }

        messages = self.conversations.list_messages(user, session_id, limit=20)
        history: list[dict[str, Any]] = []
        pending_confirmation: Optional[dict[str, Any]] = None

        for m in messages:
            history.append({"role": m.role, "content": m.content})
            if m.tool_calls_json and "pending_confirmation" in m.tool_calls_json:
                pending_confirmation = m.tool_calls_json["pending_confirmation"]

        return profile_dict, history, pending_confirmation
