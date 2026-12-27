import json
import uuid

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.agent.graph import GenieAgentService
from app.agent.schemas.agent import (
    AgentChatRequest,
    AgentChatResponse,
    AgentEvent,
    ChatMessageResponse,
    CreateSessionRequest,
    PendingConfirmationInfo,
    SessionResponse,
)
from app.agent.services.conversation_service import ConversationService
from app.core.security import bearer_scheme, extract_access_token, get_current_user
from app.db.session import get_db
from app.models.user import User

router = APIRouter(prefix="/agent", tags=["agent"])


def _sse_line(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@router.get("/sessions", response_model=list[SessionResponse])
def list_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SessionResponse]:
    rows = ConversationService(db).list_sessions(current_user)
    return [
        SessionResponse(
            id=c.id,
            title=c.title,
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in rows
    ]


@router.post("/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: CreateSessionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SessionResponse:
    conv = ConversationService(db).create_session(current_user, title=payload.title)
    return SessionResponse(
        id=conv.id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageResponse])
def get_session_messages(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ChatMessageResponse]:
    rows = ConversationService(db).list_messages(current_user, session_id)
    return [
        ChatMessageResponse(
            id=m.id,
            role=m.role,
            content=m.content,
            created_at=m.created_at,
        )
        for m in rows
    ]


@router.delete("/sessions/{session_id}")
def delete_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    ConversationService(db).delete_session(current_user, session_id)
    return {"status": "deleted", "session_id": str(session_id)}


@router.post("/chat", response_model=AgentChatResponse)
async def agent_chat(
    payload: AgentChatRequest,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentChatResponse:
    token = extract_access_token(request, credentials) or ""
    service = GenieAgentService(db, bearer_token=token, asgi_app=request.app)
    result = await service.chat(
        current_user,
        message=payload.message,
        session_id=payload.session_id,
    )
    pending = result.get("pending_confirmation")
    return AgentChatResponse(
        session_id=result["session_id"],
        reply=result["reply"],
        status=result["status"],
        pending_confirmation=PendingConfirmationInfo(**pending) if pending else None,
        events=[AgentEvent(**e) for e in result.get("events", [])],
    )


@router.post("/stream")
async def agent_stream(
    payload: AgentChatRequest,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Stream Genie execution and standardized UI events over Server-Sent Events (SSE)."""
    token = extract_access_token(request, credentials) or ""
    service = GenieAgentService(db, bearer_token=token, asgi_app=request.app)

    async def event_generator():
        try:
            result = await service.chat(
                current_user,
                message=payload.message,
                session_id=payload.session_id,
            )
            for ev in result.get("events", []):
                etype = ev.get("type")
                edata = ev.get("data") or {}
                if etype == "tool_call":
                    yield _sse_line("tool_started", edata)
                elif etype == "tool_result":
                    yield _sse_line("tool_completed", edata)
                    if edata.get("ok") and edata.get("tool") == "add_to_cart":
                        yield _sse_line("cart_updated", {"source": "agent"})
                    elif edata.get("ok") and edata.get("tool") == "place_order":
                        yield _sse_line("cart_updated", {"source": "order_placed"})
                        yield _sse_line("order_placed", {"status": "PLACED"})
                elif etype == "order_preview_data":
                    yield _sse_line("order_preview", edata)
                elif etype == "approval_required":
                    yield _sse_line("approval_required", edata)
                elif etype == "clarification_required":
                    pass  # clarification_node already emits assistant_message
                elif etype == "assistant_message":
                    yield _sse_line("message_delta", {"text": edata.get("text", "")})

            yield _sse_line(
                "done",
                {
                    "session_id": str(result["session_id"]),
                    "status": result["status"],
                    "pending_confirmation": result.get("pending_confirmation"),
                },
            )
        except Exception:
            yield _sse_line(
                "error",
                {"code": "STREAM_ERROR", "message": "Unable to complete request. Please try again."},
            )
            yield _sse_line("done", {"status": "error"})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
