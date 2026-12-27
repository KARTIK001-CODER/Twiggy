from functools import partial
from typing import Any, Optional
import uuid

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agent.nodes.approval import approval_node
from app.agent.nodes.clarification import clarification_node
from app.agent.nodes.intent import intent_node
from app.agent.nodes.planner import planner_node
from app.agent.nodes.response import response_node
from app.agent.nodes.tool_executor import tool_executor_node
from app.agent.services.conversation_service import ConversationService
from app.agent.services.mcp_client import MCPClientService
from app.agent.services.memory_service import MemoryService
from app.agent.state import AgentState
from app.models.user import User


def _route_after_intent(state: AgentState) -> str:
    if state.get("approval_action", "none") != "none":
        return "approval"
    if state.get("needs_clarification"):
        return "clarification"
    return "planner"


MAX_TOOL_HOPS = 4


def _route_after_planner(state: AgentState) -> str:
    if state.get("planned_tool_calls"):
        return "tool_executor"
    return "response"


def _route_after_executor(state: AgentState) -> str:
    results = state.get("tool_results") or []
    # Stop immediately after preview_order or if an error occurred so user gets prompt feedback
    if results and (not results[-1]["ok"] or results[-1]["tool"] == "preview_order"):
        return "response"
    if (state.get("hop_count") or 0) >= MAX_TOOL_HOPS:
        return "response"
    return "planner"


def build_genie_graph(*, mcp_client: MCPClientService, custom_llm: Any = None):
    """Compile the LangGraph StateGraph for Genie."""
    graph = StateGraph(AgentState)
    graph.add_node("intent", intent_node)
    graph.add_node("clarification", clarification_node)
    graph.add_node("approval", partial(approval_node, mcp_client=mcp_client))
    graph.add_node("planner", partial(planner_node, custom_llm=custom_llm))
    graph.add_node("tool_executor", partial(tool_executor_node, mcp_client=mcp_client))
    graph.add_node("response", response_node)

    graph.add_edge(START, "intent")
    graph.add_conditional_edges(
        "intent",
        _route_after_intent,
        {
            "approval": "approval",
            "clarification": "clarification",
            "planner": "planner",
        },
    )
    graph.add_edge("clarification", END)
    graph.add_edge("approval", "response")
    graph.add_conditional_edges(
        "planner",
        _route_after_planner,
        {
            "tool_executor": "tool_executor",
            "response": "response",
        },
    )
    graph.add_conditional_edges(
        "tool_executor",
        _route_after_executor,
        {
            "planner": "planner",
            "response": "response",
        },
    )
    graph.add_edge("response", END)
    return graph.compile()


class GenieAgentService:
    """Orchestrates persistent multi-turn Genie conversations over MCP."""

    def __init__(
        self,
        db: Session,
        *,
        bearer_token: str,
        asgi_app: Any = None,
        custom_llm: Any = None,
    ) -> None:
        self.db = db
        self.conversations = ConversationService(db)
        self.memory = MemoryService(db)
        self.mcp_client = MCPClientService(bearer_token=bearer_token, asgi_app=asgi_app)
        self.custom_llm = custom_llm

    async def chat(
        self,
        user: User,
        *,
        message: str,
        session_id: Optional[uuid.UUID] = None,
    ) -> dict[str, Any]:
        if session_id is None:
            conv = self.conversations.create_session(user, title=message[:60])
            session_id = conv.id
        else:
            self.conversations.get_session(user, session_id)

        profile, history, pending_confirmation = self.memory.load_context(user, session_id)
        self.conversations.append_message(session_id, role="user", content=message)

        compiled = build_genie_graph(mcp_client=self.mcp_client, custom_llm=self.custom_llm)
        initial_state: AgentState = {
            "user_id": user.id,
            "user_profile": profile,
            "session_id": session_id,
            "user_message": message,
            "history": history,
            "pending_confirmation": pending_confirmation,
            "events": [],
        }

        final_state = await compiled.ainvoke(initial_state)

        next_pending = final_state.get("pending_confirmation")
        reply = final_state.get("reply") or ""
        status = final_state.get("status") or "completed"

        self.conversations.append_message(
            session_id,
            role="assistant",
            content=reply,
            metadata={"pending_confirmation": next_pending, "status": status},
        )

        return {
            "session_id": session_id,
            "reply": reply,
            "status": status,
            "pending_confirmation": next_pending,
            "events": final_state.get("events") or [],
        }
