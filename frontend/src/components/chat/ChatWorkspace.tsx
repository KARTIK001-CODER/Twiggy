import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { MessageSquarePlus, RotateCcw, Send, Trash2 } from "lucide-react";
import { useSessionMessages, useSessions } from "../../hooks/useApi";
import { agentApi, streamAgentChat } from "../../services/api";
import { useUIStore } from "../../stores/uiStore";
import type { ChatMessage, OrderPreview } from "../../types/api";
import { Button } from "../ui/Button";
import {
  RichResultCards,
  type DishCardItem,
  type RestaurantCardItem,
} from "./RichResultCards";
import { ToolActivityBar, type ToolActivity } from "./ToolActivityBar";

const SUGGESTED_PROMPTS = [
  "Find spicy vegetarian food in Bengaluru",
  "Show food under ₹300 without peanuts",
  "Show my cart",
  "Preview my order",
];

export function ChatWorkspace() {
  const qc = useQueryClient();
  const activeSessionId = useUIStore((s) => s.activeSessionId);
  const setActiveSessionId = useUIStore((s) => s.setActiveSessionId);
  const setOrderPreview = useUIStore((s) => s.setOrderPreview);

  const { data: sessions = [] } = useSessions();
  const { data: persistedMessages = [] } = useSessionMessages(activeSessionId);

  const [localMessages, setLocalMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [activities, setActivities] = useState<ToolActivity[]>([]);
  const [restaurants, setRestaurants] = useState<RestaurantCardItem[]>([]);
  const [dishes, setDishes] = useState<DishCardItem[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [lastFailedMsg, setLastFailedMsg] = useState<string | null>(null);

  const bottomRef = useRef<HTMLDivElement | null>(null);
  const streamingRef = useRef(false);

  useEffect(() => {
    if (!streamingRef.current) {
      setLocalMessages(persistedMessages);
    }
  }, [persistedMessages]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [localMessages, activities, restaurants, dishes]);

  async function handleNewChat() {
    const conv = await agentApi.createSession("New food order");
    await qc.invalidateQueries({ queryKey: ["sessions"] });
    setActiveSessionId(conv.id);
    setLocalMessages([]);
    setRestaurants([]);
    setDishes([]);
    setErrorMsg(null);
  }

  async function handleDeleteSession(sessionId: string) {
    await agentApi.deleteSession(sessionId);
    if (activeSessionId === sessionId) {
      setActiveSessionId(null);
      setLocalMessages([]);
      setRestaurants([]);
      setDishes([]);
    }
    await qc.invalidateQueries({ queryKey: ["sessions"] });
  }

  async function sendMessage(text: string) {
    const trimmed = text.trim();
    if (!trimmed || streaming) return;

    setErrorMsg(null);
    setLastFailedMsg(null);
    setActivities([]);
    setRestaurants([]);
    setDishes([]);
    setInput("");
    streamingRef.current = true;
    setStreaming(true);

    let sid = activeSessionId;
    if (!sid) {
      const conv = await agentApi.createSession(trimmed.slice(0, 60));
      sid = conv.id;
      setActiveSessionId(sid);
      await qc.invalidateQueries({ queryKey: ["sessions"] });
    }

    const userMsg: ChatMessage = {
      id: `local-u-${Date.now()}`,
      role: "user",
      content: trimmed,
      created_at: new Date().toISOString(),
    };
    setLocalMessages((prev) => [...prev, userMsg]);

    let assistantText = "";

    try {
      await streamAgentChat(
        { session_id: sid, message: trimmed },
        {
          onEvent: async (type, data) => {
            if (type === "tool_started") {
              const tool = String(data.tool || "");
              setActivities((prev) => [...prev, { tool, status: "running" }]);
            } else if (type === "tool_completed") {
              const tool = String(data.tool || "");
              const ok = Boolean(data.ok);
              setActivities((prev) =>
                prev.map((a) =>
                  a.tool === tool && a.status === "running"
                    ? { ...a, status: ok ? "done" : "error" }
                    : a
                )
              );
              if (ok && Array.isArray(data.restaurants)) {
                setRestaurants(data.restaurants as RestaurantCardItem[]);
              }
              if (ok && Array.isArray(data.dishes)) {
                setDishes(data.dishes as DishCardItem[]);
              }
            } else if (type === "cart_updated") {
              await qc.invalidateQueries({ queryKey: ["cart"] });
            } else if (type === "order_preview") {
              if (data.confirmation_id && Array.isArray(data.items)) {
                setOrderPreview(data as unknown as OrderPreview);
              }
            } else if (type === "order_placed") {
              await qc.invalidateQueries({ queryKey: ["cart"] });
              await qc.invalidateQueries({ queryKey: ["orders"] });
            } else if (type === "message_delta") {
              const chunk = String(data.text || "");
              if (chunk) {
                assistantText = assistantText ? `${assistantText}\n${chunk}` : chunk;
                setLocalMessages((prev) => {
                  const last = prev[prev.length - 1];
                  if (last && last.id === "streaming-assistant") {
                    return [...prev.slice(0, -1), { ...last, content: assistantText }];
                  }
                  return [
                    ...prev,
                    {
                      id: "streaming-assistant",
                      role: "assistant",
                      content: assistantText,
                      created_at: new Date().toISOString(),
                    },
                  ];
                });
              }
            } else if (type === "error") {
              setErrorMsg(String(data.message || "Something went wrong."));
              setLastFailedMsg(trimmed);
            } else if (type === "done") {
              streamingRef.current = false;
              await qc.invalidateQueries({ queryKey: ["messages", sid] });
              await qc.invalidateQueries({ queryKey: ["sessions"] });
            }
          },
          onError: (msg) => {
            setErrorMsg(msg);
            setLastFailedMsg(trimmed);
          },
        }
      );
    } finally {
      streamingRef.current = false;
      setStreaming(false);
    }
  }

  return (
    <div className="flex h-[calc(100vh-5.5rem)] overflow-hidden rounded-2xl border border-[#E8E0D2] bg-white shadow-xs">
      {/* Sessions Sidebar */}
      <div className="hidden w-56 flex-col border-r border-[#F3EDE2] bg-[#FAF7F2]/60 p-3 md:flex">
        <Button variant="secondary" size="sm" onClick={handleNewChat} className="w-full">
          <MessageSquarePlus className="mr-1.5 h-4 w-4" />
          New Chat
        </Button>

        <div className="mt-3 flex-1 space-y-1 overflow-y-auto">
          {sessions.map((s) => (
            <div
              key={s.id}
              className={`group flex items-center gap-1 rounded-xl px-2 py-1.5 transition-colors ${
                s.id === activeSessionId
                  ? "bg-white text-[#D94E28] shadow-xs"
                  : "text-[#6B655D] hover:bg-white/70 hover:text-[#1F1D1A]"
              }`}
            >
              <button
                type="button"
                onClick={() => {
                  setActiveSessionId(s.id);
                  setRestaurants([]);
                  setDishes([]);
                }}
                className="min-w-0 flex-1 truncate px-1 py-0.5 text-left text-xs font-medium"
              >
                {s.title || "Food order chat"}
              </button>
              <button
                type="button"
                aria-label={`Delete chat ${s.title || s.id}`}
                onClick={(e) => {
                  e.stopPropagation();
                  handleDeleteSession(s.id);
                }}
                className="shrink-0 rounded-lg p-1 text-[#6B655D] opacity-70 hover:bg-red-50 hover:text-red-600 group-hover:opacity-100"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* Main Chat Pane */}
      <div className="flex flex-1 flex-col">
        <div className="flex items-center justify-between border-b border-[#F3EDE2] px-4 py-3 md:hidden">
          <span className="text-sm font-semibold">Genie Assistant</span>
          <Button variant="secondary" size="sm" onClick={handleNewChat}>
            <MessageSquarePlus className="mr-1 h-3.5 w-3.5" />
            New
          </Button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-6">
          {localMessages.length === 0 && (
            <div className="mx-auto max-w-md py-12 text-center">
              <h1 className="text-xl font-bold text-[#1F1D1A]">What are you craving today?</h1>
              <p className="mt-1.5 text-sm text-[#6B655D]">
                Genie respects your dietary preferences, allergies, and budget automatically.
              </p>
              <div className="mt-5 flex flex-wrap justify-center gap-2">
                {SUGGESTED_PROMPTS.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => sendMessage(p)}
                    className="rounded-full border border-[#E8E0D2] bg-[#FAF7F2] px-3 py-1.5 text-xs font-medium text-[#1F1D1A] hover:border-[#D94E28] hover:text-[#D94E28]"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          )}

          {localMessages.map((m) => (
            <div
              key={m.id}
              className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm whitespace-pre-wrap ${
                  m.role === "user"
                    ? "bg-[#D94E28] text-white"
                    : "border border-[#E8E0D2] bg-[#FAF7F2] text-[#1F1D1A]"
                }`}
              >
                {m.content}
              </div>
            </div>
          ))}

          {activities.length > 0 && <ToolActivityBar activities={activities} />}

          <RichResultCards
            restaurants={restaurants}
            dishes={dishes}
            onViewMenu={(id, name) => sendMessage(`Show menu for ${name} (${id})`)}
          />

          {errorMsg && (
            <div className="flex items-center justify-between rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
              <span>{errorMsg}</span>
              {lastFailedMsg && (
                <button
                  type="button"
                  onClick={() => sendMessage(lastFailedMsg)}
                  className="ml-3 inline-flex items-center gap-1 font-semibold underline"
                >
                  <RotateCcw className="h-3 w-3" />
                  Retry
                </button>
              )}
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage(input);
          }}
          className="border-t border-[#F3EDE2] bg-white p-3 sm:p-4"
        >
          <div className="flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Genie for restaurants, menus, cart updates..."
              disabled={streaming}
              className="flex-1 rounded-xl border border-[#E8E0D2] bg-[#FAF7F2] px-4 py-2.5 text-sm focus:border-[#D94E28] focus:outline-none"
            />
            <Button type="submit" disabled={streaming || !input.trim()}>
              <Send className="h-4 w-4" />
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
