import type {
  Address,
  Cart,
  ChatMessage,
  ChatSession,
  DietPreference,
  Order,
  OrderPreview,
  PaginatedOrders,
  SSEEventType,
  StreamCallbacks,
  User,
} from "../types/api";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const API_BASE = `${(import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "")}/api`;

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init.headers || {}),
    },
  });

  if (!res.ok) {
    let code = "REQUEST_FAILED";
    let message = `Request failed with status ${res.status}`;
    try {
      const body = await res.json();
      if (body?.error) {
        code = body.error.code || code;
        message = body.error.message || message;
      } else if (body?.detail) {
        if (typeof body.detail === "object") {
          code = body.detail.code || code;
          message = body.detail.message || message;
        } else {
          message = String(body.detail);
        }
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(res.status, code, message);
  }

  return (await res.json()) as T;
}

export const authApi = {
  me: () => request<User>("/auth/me"),
  login: (email: string, password: string) =>
    request<{ user: User }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    diet_preference?: DietPreference | null;
    allergens?: string[];
    default_city?: string;
    default_budget_inr?: number | null;
  }) =>
    request<{ user: User }>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  logout: () => request<{ status: string }>("/auth/logout", { method: "POST" }),
  updateProfile: (payload: {
    full_name?: string;
    diet_preference?: DietPreference | null;
    allergens?: string[];
    default_city?: string;
    default_budget_inr?: number | null;
  }) =>
    request<User>("/auth/me", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  listAddresses: () => request<Address[]>("/addresses"),
  createAddress: (payload: {
    label: string;
    address_line: string;
    city: string;
    lat: number;
    lng: number;
    is_default: boolean;
  }) =>
    request<Address>("/addresses", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

export const cartApi = {
  getCart: () => request<Cart>("/cart"),
  addItem: (dish_id: string, quantity: number, replace_cart = false) =>
    request<Cart>("/cart/items", {
      method: "POST",
      body: JSON.stringify({ dish_id, quantity, replace_cart }),
    }),
  updateItem: (itemId: string, quantity: number) =>
    request<Cart>(`/cart/items/${itemId}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    }),
  removeItem: (itemId: string) =>
    request<Cart>(`/cart/items/${itemId}`, { method: "DELETE" }),
  clearCart: () => request<Cart>("/cart", { method: "DELETE" }),
};

export const ordersApi = {
  preview: (payload: { address_id?: string; max_budget_inr?: number } = {}) =>
    request<OrderPreview>("/orders/preview", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  placeConfirmed: (payload: {
    confirmation_id: string;
    high_value_confirmed?: boolean;
    idempotency_key?: string;
  }) =>
    request<Order>("/orders/place", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  list: (page = 1, page_size = 20) =>
    request<PaginatedOrders>(`/orders?page=${page}&page_size=${page_size}`),
  get: (orderId: string) => request<Order>(`/orders/${orderId}`),
  cancel: (orderId: string) =>
    request<Order>(`/orders/${orderId}/cancel`, { method: "POST" }),
};

export const agentApi = {
  listSessions: () => request<ChatSession[]>("/agent/sessions"),
  createSession: (title?: string) =>
    request<ChatSession>("/agent/sessions", {
      method: "POST",
      body: JSON.stringify({ title }),
    }),
  listMessages: (sessionId: string) =>
    request<ChatMessage[]>(`/agent/sessions/${sessionId}/messages`),
  deleteSession: (sessionId: string) =>
    request<{ status: string; session_id: string }>(`/agent/sessions/${sessionId}`, {
      method: "DELETE",
    }),
};

export async function streamAgentChat(
  payload: { session_id?: string | null; message: string },
  callbacks: StreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE}/agent/stream`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(payload),
    signal,
  });

  if (!res.ok || !res.body) {
    const msg = `Chat stream failed (${res.status})`;
    callbacks.onError?.(msg);
    callbacks.onEvent("error", { message: msg });
    callbacks.onEvent("done", { status: "error" });
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let sawDone = false;

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const chunks = buffer.split("\n\n");
      buffer = chunks.pop() || "";

      for (const chunk of chunks) {
        let eventName: SSEEventType = "message_delta";
        let dataRaw = "";
        for (const line of chunk.split("\n")) {
          if (line.startsWith("event:")) {
            eventName = line.slice(6).trim() as SSEEventType;
          } else if (line.startsWith("data:")) {
            dataRaw += line.slice(5).trim();
          }
        }
        if (!dataRaw) continue;
        try {
          const parsed = JSON.parse(dataRaw) as Record<string, unknown>;
          if (eventName === "done") sawDone = true;
          callbacks.onEvent(eventName, parsed);
        } catch {
          // ignore malformed SSE chunk safely
        }
      }
    }
  } finally {
    if (!sawDone) {
      callbacks.onEvent("done", { status: "incomplete" });
    }
  }
}
