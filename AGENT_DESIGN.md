# Twiggy Genie — Agent Design (`AGENT_DESIGN.md`)

> **Framework:** LangGraph (`StateGraph`) + Groq (`ChatGroq`, configurable via `GROQ_MODEL`) + Official MCP Python SDK (`MCPClientService`).

---

## 1. Graph Architecture

```mermaid
flowchart LR
    START --> intent["intent_node"]
    intent -- "explicit / high-value / ambiguous approval" --> approval["approval_node"]
    intent -- "missing constraint" --> clarification["clarification_node"]
    intent -- "normal request" --> planner["planner_node (Groq + 7 MCP tools)"]
    planner -- "has tool_calls" --> executor["tool_executor_node"]
    planner -- "no tool_calls" --> response["response_node"]
    executor --> response
    approval --> response
    clarification --> END
    response --> END
```

---

## 2. Decision & Safety Rules

1. **When to Search / Modify Cart:** `planner_node` binds Groq to the 7 non-placing MCP tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `track_order`, `cancel_order`). `place_order` is **never** exposed to the LLM.
2. **When to Clarify:** `intent_node` routes generic requests (e.g., `"order food"`) to `clarification_node` **only** when the user's `UserProfile` lacks the required constraint (e.g., `diet_preference` is `None`).
3. **When to Request Approval:**
   - Calling `preview_order` stores `pending_confirmation` (`confirmation_id`, `total_inr`, `requires_high_value_confirmation`, `expires_at`) in PostgreSQL `conversation_messages.tool_calls_json` and sets `status = "awaiting_approval"`.
   - Any subsequent `add_to_cart` clears `pending_confirmation`, forcing a new `preview_order`.
   - Ambiguous replies (`"ok"`, `"looks good"`) are rejected by `approval_node` without calling `place_order`.
   - Explicit approval (`"Yes, place the order"`) places standard orders (`<= ₹2,000`), or transitions `> ₹2,000` orders to `awaiting_high_value_approval` until the user sends an additional high-value confirmation (`"Confirm high-value order"`).
4. **Streaming Readiness:** Every node appends structured `AgentEvent` items (`status`, `tool_call`, `tool_result`, `clarification_required`, `approval_required`, `assistant_message`) without exposing hidden chain-of-thought or bearer tokens.
