from typing import Any

from app.agent.state import AgentState


def clarification_node(state: AgentState) -> dict[str, Any]:
    """Emit a single clear clarifying question without guessing missing constraints."""
    question = state.get("clarification_question") or "Could you clarify what dish or restaurant you would like?"
    events = list(state.get("events") or [])
    events.append({"type": "clarification_required", "data": {"question": question}})
    events.append({"type": "assistant_message", "data": {"text": question}})
    return {
        "reply": question,
        "status": "clarification_required",
        "events": events,
    }
