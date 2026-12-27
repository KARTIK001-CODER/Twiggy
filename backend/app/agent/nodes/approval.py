from typing import Any

from app.agent.services.mcp_client import MCPClientService
from app.agent.state import AgentState


async def approval_node(state: AgentState, *, mcp_client: MCPClientService) -> dict[str, Any]:
    """Deterministic approval gate enforcing explicit confirmation and >₹2,000 high-value approval."""
    action = state.get("approval_action", "none")
    pending = state.get("pending_confirmation")
    events = list(state.get("events") or [])

    if action == "reject_ambiguous":
        msg = (
            "Please confirm explicitly before I place your order (for example: "
            "'Yes, place the order' or 'Confirm and order')."
        )
        events.append({"type": "approval_required", "data": pending or {}})
        return {
            "reply": msg,
            "status": "awaiting_approval",
            "events": events,
        }

    if action == "need_high_value" and pending is not None:
        total = pending.get("total_inr", 0)
        msg = (
            f"This order total is ₹{total}, which exceeds ₹2,000. "
            "For your safety, please reply 'Confirm high-value order' to finalize placement."
        )
        events.append({"type": "approval_required", "data": {**pending, "high_value_step": True}})
        return {
            "reply": msg,
            "status": "awaiting_high_value_approval",
            "pending_confirmation": pending,
            "events": events,
        }

    if action in ("approve_standard", "approve_high_value") and pending is not None:
        conf_id = pending["confirmation_id"]
        hv_confirmed = action == "approve_high_value"
        events.append(
            {
                "type": "tool_call",
                "data": {
                    "tool": "place_order",
                    "arguments": {"high_value_confirmed": hv_confirmed},
                },
            }
        )
        outcome = await mcp_client.call_tool(
            "place_order",
            {"confirmation_id": conf_id, "high_value_confirmed": hv_confirmed},
        )
        events.append(
            {
                "type": "tool_result",
                "data": {
                    "tool": "place_order",
                    "ok": outcome.ok,
                    "error_code": outcome.error_code,
                },
            }
        )

        if not outcome.ok:
            # Clear stale/expired confirmation if expired or already used
            next_pending = None if outcome.error_code in ("CONFIRMATION_EXPIRED", "CONFIRMATION_ALREADY_USED", "CART_MODIFIED_AFTER_PREVIEW") else pending
            return {
                "reply": outcome.error_message or "Could not place the order.",
                "status": "error",
                "pending_confirmation": next_pending,
                "error": outcome.error_code,
                "events": events,
            }

        order = outcome.data
        msg = (
            f"Order placed successfully! Order ID: {order.get('id')}, "
            f"Status: {order.get('status')}, Total: ₹{order.get('total_inr')}."
        )
        return {
            "reply": msg,
            "status": "completed",
            "pending_confirmation": None,
            "tool_results": [{"tool": "place_order", "ok": True, "data": order}],
            "events": events,
        }

    return {
        "reply": "There is no pending order confirmation. Would you like me to preview your cart first?",
        "status": "completed",
        "events": events,
    }
