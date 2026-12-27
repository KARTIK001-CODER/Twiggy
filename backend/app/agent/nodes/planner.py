from typing import Any, Literal, Optional

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_groq import ChatGroq
from pydantic import BaseModel, Field

from app.agent.prompts.system import build_system_prompt
from app.agent.state import AgentState
from app.core.config import get_settings


class SearchRestaurantsInput(BaseModel):
    city: Optional[str] = None
    cuisine: Optional[str] = None
    vegetarian: Optional[bool] = None
    max_price: Optional[int] = Field(default=None, ge=0)
    min_rating: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    max_eta: Optional[int] = Field(default=None, ge=1)
    is_open: Optional[bool] = True
    query: Optional[str] = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=10, ge=1, le=25)


class GetMenuInput(BaseModel):
    restaurant_id: str = Field(min_length=1, max_length=16)
    veg_type: Optional[Literal["veg", "egg", "nonveg"]] = None
    jain_friendly: Optional[bool] = None
    max_spice_level: Optional[int] = Field(default=None, ge=0, le=5)
    exclude_allergens: Optional[list[str]] = None
    max_price: Optional[int] = Field(default=None, ge=0)
    query: Optional[str] = None


class AddToCartInput(BaseModel):
    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(ge=1, le=20)
    replace_cart: bool = False


class ViewCartInput(BaseModel):
    pass


class PreviewOrderInput(BaseModel):
    max_budget_inr: Optional[int] = Field(default=None, ge=0)


class TrackOrderInput(BaseModel):
    order_id: Optional[str] = Field(
        default=None,
        description="Optional order UUID. Omit to fetch the user's most recent order.",
    )


class CancelOrderInput(BaseModel):
    order_id: str = Field(min_length=1)


# NOTE: place_order is intentionally EXCLUDED from LLM-callable tools.
# Only the deterministic approval_node can invoke place_order after explicit user consent.
LLM_TOOL_SCHEMAS = [
    {"name": "search_restaurants", "description": "Search restaurants by city, cuisine, vegetarian availability, max price, min rating, max ETA, and query.", "parameters": SearchRestaurantsInput.model_json_schema()},
    {"name": "get_menu", "description": "Get menu dishes for a restaurant with dietary, Jain, spice level, allergen, and price filters.", "parameters": GetMenuInput.model_json_schema()},
    {"name": "add_to_cart", "description": "Add a dish to the user's cart.", "parameters": AddToCartInput.model_json_schema()},
    {"name": "view_cart", "description": "View the user's current cart and totals.", "parameters": ViewCartInput.model_json_schema()},
    {"name": "preview_order", "description": "Validate cart safety and budget and generate an order preview for explicit user approval.", "parameters": PreviewOrderInput.model_json_schema()},
    {"name": "track_order", "description": "Track an existing order by order_id, or omit order_id to check the user's most recent order.", "parameters": TrackOrderInput.model_json_schema()},
    {"name": "cancel_order", "description": "Cancel an eligible order by order_id.", "parameters": CancelOrderInput.model_json_schema()},
]


def _build_groq_llm():
    settings = get_settings()
    if not settings.GROQ_API_KEY:
        return None
    llm = ChatGroq(
        model=settings.GROQ_MODEL,
        api_key=settings.GROQ_API_KEY,
        temperature=0.0,
        max_tokens=1024,
    )
    return llm.bind_tools(LLM_TOOL_SCHEMAS)


async def planner_node(state: AgentState, *, custom_llm: Any = None) -> dict[str, Any]:
    """Use Groq LLM to plan MCP tool calls or produce a conversational response."""
    events = list(state.get("events") or [])
    events.append({"type": "status", "data": {"step": "planning"}})

    llm = custom_llm if custom_llm is not None else _build_groq_llm()
    if llm is None:
        return {
            "reply": "The AI planner is not configured (GROQ_API_KEY is missing).",
            "status": "error",
            "error": "LLM_NOT_CONFIGURED",
            "planned_tool_calls": [],
            "events": events,
        }

    system_prompt = build_system_prompt(
        state.get("user_profile") or {},
        state.get("pending_confirmation"),
    )
    lc_messages: list[Any] = [SystemMessage(content=system_prompt)]
    for msg in state.get("history") or []:
        role = msg.get("role")
        content = msg.get("content", "")
        if role == "user":
            lc_messages.append(HumanMessage(content=content))
        elif role == "assistant":
            lc_messages.append(AIMessage(content=content))
    lc_messages.append(HumanMessage(content=state.get("user_message", "")))
    for tm in state.get("turn_messages") or []:
        if tm["type"] == "ai":
            lc_messages.append(AIMessage(content=tm.get("content", ""), tool_calls=tm.get("tool_calls", [])))
        elif tm["type"] == "tool":
            lc_messages.append(ToolMessage(content=tm["content"], tool_call_id=tm["tool_call_id"], name=tm["name"]))

    try:
        ai_msg = await llm.ainvoke(lc_messages)
    except Exception:
        return {
            "reply": "I'm having trouble connecting to the AI service right now. Please try again in a moment.",
            "status": "error",
            "error": "LLM_ERROR",
            "planned_tool_calls": [],
            "events": events,
        }

    tool_calls = getattr(ai_msg, "tool_calls", None) or []
    planned = [
        {"id": tc.get("id") or f"call_{idx}", "name": tc["name"], "args": tc.get("args") or {}}
        for idx, tc in enumerate(tool_calls)
        if tc.get("name") != "place_order"  # Defense-in-depth: never allow LLM to invoke place_order
    ]

    turn_messages = list(state.get("turn_messages") or [])
    if planned:
        turn_messages.append(
            {
                "type": "ai",
                "content": getattr(ai_msg, "content", "") or "",
                "tool_calls": [
                    {"id": p["id"], "name": p["name"], "args": p["args"], "type": "tool_call"}
                    for p in planned
                ],
            }
        )

    return {
        "planned_tool_calls": planned,
        "turn_messages": turn_messages,
        "hop_count": (state.get("hop_count") or 0) + (1 if planned else 0),
        "reply": getattr(ai_msg, "content", "") or "",
        "events": events,
    }
