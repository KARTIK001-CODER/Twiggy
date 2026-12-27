import re
from typing import Any

from app.agent.state import AgentState

EXPLICIT_APPROVAL_PATTERNS = [
    r"\byes[,!\s]+place\s+(the\s+)?order\b",
    r"\bconfirm\s+and\s+order\b",
    r"\bgo\s+ahead\s+and\s+order\b",
    r"\byes[,!\s]+confirm\b",
    r"\bplace\s+the\s+order\b",
    r"\bconfirm\s+(the\s+)?order\b",
]

HIGH_VALUE_APPROVAL_PATTERNS = [
    r"\bconfirm\s+high[\s-]?value\b",
    r"\bapprove\s+high[\s-]?value\b",
    r"\byes[,!\s]+i\s+approve\b",
    r"\byes[,!\s]+confirm\s+high[\s-]?value\b",
]

AMBIGUOUS_APPROVAL_WORDS = {
    "ok",
    "okay",
    "looks good",
    "sounds good",
    "maybe",
    "sure",
    "fine",
    "hmm",
    "alright",
}

DIET_KEYWORDS = ("veg", "vegetarian", "nonveg", "non-veg", "jain", "egg", "eggetarian")


def _matches_any(text: str, patterns: list[str]) -> bool:
    return any(re.search(p, text) for p in patterns)


def intent_node(state: AgentState) -> dict[str, Any]:
    """Classify user intent, detect explicit order approvals, or flag ambiguous requests."""
    msg = (state.get("user_message") or "").strip()
    lowered = msg.lower()
    pending = state.get("pending_confirmation")
    profile = state.get("user_profile") or {}
    events = list(state.get("events") or [])
    events.append({"type": "status", "data": {"step": "understanding_intent"}})

    if pending:
        if _matches_any(lowered, HIGH_VALUE_APPROVAL_PATTERNS):
            return {
                "intent": "order_approval",
                "approval_action": "approve_high_value",
                "needs_clarification": False,
                "events": events,
            }
        if _matches_any(lowered, EXPLICIT_APPROVAL_PATTERNS):
            if pending.get("requires_high_value_confirmation") and not pending.get("high_value_approved"):
                return {
                    "intent": "order_approval",
                    "approval_action": "need_high_value",
                    "needs_clarification": False,
                    "events": events,
                }
            return {
                "intent": "order_approval",
                "approval_action": "approve_standard",
                "needs_clarification": False,
                "events": events,
            }
        if lowered.strip(".!") in AMBIGUOUS_APPROVAL_WORDS:
            return {
                "intent": "order_approval",
                "approval_action": "reject_ambiguous",
                "needs_clarification": False,
                "events": events,
            }

    # Ambiguous generic food request when user profile has no diet preference
    generic_food_request = lowered in {"order food", "order something", "find food", "i am hungry", "get me food"}
    if generic_food_request and not profile.get("diet_preference") and not any(k in lowered for k in DIET_KEYWORDS):
        return {
            "intent": "clarify",
            "approval_action": "none",
            "needs_clarification": True,
            "clarification_question": "Do you want vegetarian, eggetarian, Jain, or non-vegetarian food?",
            "events": events,
        }

    return {
        "intent": "plan_and_execute",
        "approval_action": "none",
        "needs_clarification": False,
        "events": events,
    }
