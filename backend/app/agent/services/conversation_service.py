from typing import Any, Optional
import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.conversation import Conversation, ConversationMessage
from app.models.user import User


class ConversationService:
    """Persists Genie multi-turn conversations and messages in PostgreSQL."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_session(self, user: User, title: Optional[str] = None) -> Conversation:
        conv = Conversation(user_id=user.id, title=title)
        self.db.add(conv)
        self.db.commit()
        self.db.refresh(conv)
        return conv

    def list_sessions(self, user: User, *, limit: int = 25) -> list[Conversation]:
        stmt = (
            select(Conversation)
            .where(Conversation.user_id == user.id)
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())

    def get_session(self, user: User, session_id: uuid.UUID) -> Conversation:
        conv = self.db.get(Conversation, session_id)
        if conv is None:
            raise DomainError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="SESSION_NOT_FOUND",
                message="Conversation session was not found.",
            )
        if conv.user_id != user.id:
            raise DomainError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="FORBIDDEN",
                message="You do not have access to this conversation.",
            )
        return conv

    def list_messages(
        self, user: User, session_id: uuid.UUID, *, limit: int = 30
    ) -> list[ConversationMessage]:
        self.get_session(user, session_id)
        stmt = (
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == session_id)
            .order_by(ConversationMessage.created_at.desc())
            .limit(limit)
        )
        rows = list(self.db.scalars(stmt).all())
        rows.reverse()
        return rows

    def delete_session(self, user: User, session_id: uuid.UUID) -> None:
        conv = self.get_session(user, session_id)
        self.db.delete(conv)
        self.db.commit()

    def append_message(
        self,
        session_id: uuid.UUID,
        *,
        role: str,
        content: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> ConversationMessage:
        msg = ConversationMessage(
            conversation_id=session_id,
            role=role,
            content=content,
            tool_calls_json=metadata,
        )
        self.db.add(msg)
        self.db.commit()
        self.db.refresh(msg)
        return msg
