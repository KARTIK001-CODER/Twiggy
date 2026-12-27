from typing import Any

from app.agent.state import AgentState


def _format_tool_results(results: list[dict[str, Any]]) -> tuple[str, str]:
    """Deterministically format MCP tool results into an accurate user-facing response."""
    lines: list[str] = []
    status = "completed"

    for r in results:
        tool = r["tool"]
        if not r["ok"]:
            status = "error"
            lines.append(r.get("error_message") or f"{tool} failed.")
            continue

        data = r["data"]
        if tool == "search_restaurants":
            items = data.get("items", [])
            if not items:
                lines.append("No restaurants matched your filters.")
            else:
                names = [f"{it['name']} ({it['id']}, {it['cuisine']}, rating {it['rating']})" for it in items[:5]]
                lines.append(f"Found {data.get('total', len(items))} restaurants: " + "; ".join(names))
        elif tool == "get_menu":
            rest = data.get("restaurant", {})
            items = data.get("items", [])
            dishes = [f"{d['name']} ({d['id']}, ₹{d['price']}, {d['veg_type']})" for d in items[:5]]
            lines.append(f"Menu for {rest.get('name', rest.get('id'))}: " + (", ".join(dishes) if dishes else "No matching dishes."))
        elif tool == "add_to_cart":
            lines.append(
                f"Cart updated ({data.get('restaurant_name', '')}): {len(data.get('items', []))} item(s), "
                f"Subtotal ₹{data.get('subtotal_inr')}, Total ₹{data.get('total_inr')}."
            )
        elif tool == "view_cart":
            items = data.get("items", [])
            if not items:
                lines.append("Your cart is currently empty.")
            else:
                summary = ", ".join(f"{i['dish_name']} x{i['quantity']} (₹{i['line_total_inr']})" for i in items)
                lines.append(f"Your cart: {summary}. Total: ₹{data.get('total_inr')} (Subtotal ₹{data.get('subtotal_inr')}, Fee ₹{data.get('delivery_fee_inr')}, Tax ₹{data.get('tax_inr')}).")
        elif tool == "preview_order":
            status = "awaiting_approval"
            hv_note = ""
            if data.get("requires_high_value_confirmation"):
                hv_note = " Note: This order exceeds ₹2,000 and requires additional high-value approval."
            lines.append(
                f"Order preview ready for {data.get('restaurant_name')}: Total ₹{data.get('total_inr')}, "
                f"ETA ~{data.get('estimated_eta_minutes')} mins.{hv_note} "
                "Please reply 'Yes, place the order' to confirm."
            )
        elif tool == "place_order":
            lines.append(
                f"Order placed successfully! Order ID: {data.get('id')}, "
                f"Status: {data.get('status')}, Total: ₹{data.get('total_inr')}."
            )
        elif tool == "track_order":
            items = data.get("items", [])
            item_str = ", ".join(
                f"{i['dish_name_snapshot']} x{i['quantity']} (₹{i['line_total_inr']})" for i in items
            )
            rest = data.get("restaurant_name") or data.get("restaurant_id")
            lines.append(
                f"Order {data.get('id')} ({rest}) is currently {data.get('status')}: "
                f"{item_str}. Total: ₹{data.get('total_inr')}."
            )
        elif tool == "cancel_order":
            lines.append(f"Order {data.get('id')} has been {data.get('status')}.")

    return "\n".join(lines) if lines else "Done.", status


def response_node(state: AgentState) -> dict[str, Any]:
    """Finalize the assistant response without exposing hidden chain-of-thought."""
    events = list(state.get("events") or [])
    if state.get("reply") and not state.get("tool_results"):
        final_reply = state["reply"]
        final_status = state.get("status") or "completed"
    else:
        results = state.get("tool_results") or []
        final_reply, final_status = _format_tool_results(results)

    events.append({"type": "assistant_message", "data": {"text": final_reply}})
    return {
        "reply": final_reply,
        "status": final_status,
        "events": events,
    }
