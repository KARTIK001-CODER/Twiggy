from contextvars import ContextVar
import json
from typing import Any
import uuid

from fastapi import HTTPException, status
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.security import decode_access_token
import app.db.session as db_session
from app.models.user import User

current_mcp_user_id: ContextVar[uuid.UUID | None] = ContextVar("current_mcp_user_id", default=None)


def get_authenticated_mcp_user_id() -> uuid.UUID:
    """Return the authenticated user ID bound to the current MCP request context."""
    user_id = current_mcp_user_id.get()
    if user_id is None:
        raise PermissionError("Unauthenticated MCP execution context.")
    return user_id


class MCPAuthMiddleware:
    """ASGI middleware enforcing Bearer JWT authentication on the /mcp endpoint."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        auth_header = headers.get("authorization", "")

        if not auth_header.lower().startswith("bearer "):
            resp = JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"error": {"code": "NOT_AUTHENTICATED", "message": "Missing Bearer token."}},
                headers={"WWW-Authenticate": "Bearer"},
            )
            await resp(scope, receive, send)
            return

        raw_token = auth_header[7:].strip()
        if not raw_token:
            resp = JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"error": {"code": "NOT_AUTHENTICATED", "message": "Empty Bearer token."}},
                headers={"WWW-Authenticate": "Bearer"},
            )
            await resp(scope, receive, send)
            return

        try:
            payload = decode_access_token(raw_token)
            user_id = uuid.UUID(str(payload.get("sub", "")))
        except HTTPException as exc:
            detail: Any = exc.detail if isinstance(exc.detail, dict) else {"code": "INVALID_TOKEN", "message": str(exc.detail)}
            resp = JSONResponse(
                status_code=exc.status_code,
                content={"error": detail},
                headers={"WWW-Authenticate": "Bearer"},
            )
            await resp(scope, receive, send)
            return
        except ValueError:
            resp = JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"error": {"code": "INVALID_TOKEN", "message": "Malformed user identifier in token."}},
                headers={"WWW-Authenticate": "Bearer"},
            )
            await resp(scope, receive, send)
            return

        db = db_session.get_session_factory()()
        try:
            user = db.get(User, user_id)
            if user is None:
                resp = JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"error": {"code": "USER_NOT_FOUND", "message": "Authenticated user does not exist."}},
                    headers={"WWW-Authenticate": "Bearer"},
                )
                await resp(scope, receive, send)
                return
            if not user.is_active:
                resp = JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"error": {"code": "USER_INACTIVE", "message": "User account is inactive."}},
                )
                await resp(scope, receive, send)
                return
        finally:
            db.close()

        ctx_token = current_mcp_user_id.set(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            current_mcp_user_id.reset(ctx_token)
