from dataclasses import dataclass
import json
from typing import Any, Optional

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.config import get_settings


@dataclass
class MCPToolOutcome:
    ok: bool
    tool_name: str
    data: dict[str, Any]
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class MCPClientService:
    """Official MCP Python SDK Streamable HTTP client bound to a user's Bearer token."""

    def __init__(
        self,
        bearer_token: str,
        *,
        mcp_url: Optional[str] = None,
        asgi_app: Any = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._bearer_token = bearer_token
        self._mcp_url = mcp_url or get_settings().MCP_SERVER_URL
        self._asgi_app = asgi_app
        self._timeout = timeout_seconds

    def _build_http_client(self) -> httpx2.AsyncClient:
        headers = {"Authorization": f"Bearer {self._bearer_token}"}
        if self._asgi_app is not None:
            transport = httpx2.ASGITransport(app=self._asgi_app)
            return httpx2.AsyncClient(
                transport=transport,
                base_url="http://127.0.0.1:8000",
                headers=headers,
                timeout=self._timeout,
            )
        return httpx2.AsyncClient(headers=headers, timeout=self._timeout)

    def _target_url(self) -> str:
        if self._asgi_app is not None:
            return "http://127.0.0.1:8000/mcp"
        return self._mcp_url

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> MCPToolOutcome:
        """Execute one of the 8 MCP tools over Streamable HTTP with Bearer auth."""
        args = arguments or {}
        try:
            async with self._build_http_client() as http_client:
                async with streamable_http_client(self._target_url(), http_client=http_client) as (
                    read_stream,
                    write_stream,
                ):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        result = await session.call_tool(name, args)

                        if result.is_error:
                            raw_text = ""
                            for block in result.content:
                                if hasattr(block, "text"):
                                    raw_text += block.text
                            code = "MCP_TOOL_ERROR"
                            msg = raw_text or f"Tool '{name}' failed."
                            try:
                                parsed = json.loads(raw_text)
                                if isinstance(parsed, dict):
                                    code = parsed.get("code", code)
                                    msg = parsed.get("message", msg)
                            except Exception:
                                pass
                            return MCPToolOutcome(
                                ok=False,
                                tool_name=name,
                                data={},
                                error_code=code,
                                error_message=msg,
                            )

                        payload = result.structured_content if isinstance(result.structured_content, dict) else {}
                        if not payload:
                            for block in result.content:
                                if hasattr(block, "text"):
                                    try:
                                        parsed = json.loads(block.text)
                                        if isinstance(parsed, dict):
                                            payload = parsed
                                            break
                                    except Exception:
                                        payload = {"text": block.text}
                        return MCPToolOutcome(ok=True, tool_name=name, data=payload)
        except Exception as exc:
            import logging
            logging.getLogger(__name__).exception("MCPClientService.call_tool failed for %s", name)
            return MCPToolOutcome(
                ok=False,
                tool_name=name,
                data={},
                error_code="MCP_CONNECTION_ERROR",
                error_message="Unable to reach the ordering service right now. Please try again.",
                # Never expose raw tokens or internal tracebacks
            )
