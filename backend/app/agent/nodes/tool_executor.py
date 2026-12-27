import json
from typing import Any

from app.agent.services.mcp_client import MCPClientService
from app.agent.state import AgentState


async def tool_executor_node(state: AgentState, *, mcp_client: MCPClientService) -> dict[str, Any]:
    """Execute planned MCP tool calls via MCPClientService and update pending confirmation state."""
    planned = state.get("planned_tool_calls") or []
    events = list(state.get("events") or [])
    results: list[dict[str, Any]] = list(state.get("tool_results") or [])
    turn_messages: list[dict[str, Any]] = list(state.get("turn_messages") or [])
    pending_confirmation = state.get("pending_confirmation")

    for idx, call in enumerate(planned):
        name = call["name"]
        call_id = call.get("id") or f"call_{idx}"
        args = call.get("args") or {}
        if name == "place_order":
            continue  # Never execute place_order from planner

        events.append({"type": "tool_call", "data": {"tool": name, "arguments": args}})
        outcome = await mcp_client.call_tool(name, args)

        tool_result_event: dict[str, Any] = {
            "tool": name,
            "ok": outcome.ok,
            "error_code": outcome.error_code,
        }
        if outcome.ok:
            if name == "search_restaurants":
                tool_result_event["restaurants"] = outcome.data.get("items", [])[:6]
            elif name == "get_menu":
                tool_result_event["restaurant"] = outcome.data.get("restaurant")
                tool_result_event["dishes"] = outcome.data.get("items", [])[:12]

        events.append({"type": "tool_result", "data": tool_result_event})

        if outcome.ok:
            if name == "add_to_cart":
                pending_confirmation = None
            elif name == "preview_order":
                pending_confirmation = {
                    "confirmation_id": outcome.data["confirmation_id"],
                    "total_inr": outcome.data["total_inr"],
                    "requires_high_value_confirmation": outcome.data["requires_high_value_confirmation"],
                    "high_value_approved": False,
                    "expires_at": str(outcome.data["expires_at"]),
                }
                events.append({"type": "order_preview_data", "data": outcome.data})
                events.append({"type": "approval_required", "data": pending_confirmation})

        tool_payload = (
            outcome.data
            if outcome.ok
            else {"error_code": outcome.error_code, "error_message": outcome.error_message}
        )
        turn_messages.append(
            {
                "type": "tool",
                "tool_call_id": call_id,
                "name": name,
                "content": json.dumps(tool_payload, default=str),
            }
        )

        results.append(
            {
                "tool": name,
                "ok": outcome.ok,
                "data": outcome.data,
                "error_code": outcome.error_code,
                "error_message": outcome.error_message,
            }
        )

    return {
        "tool_results": results,
        "turn_messages": turn_messages,
        "planned_tool_calls": [],
        "pending_confirmation": pending_confirmation,
        "events": events,
    }
