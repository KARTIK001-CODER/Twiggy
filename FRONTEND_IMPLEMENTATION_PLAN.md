# Twiggy Genie — Frontend Implementation Plan (`FRONTEND_IMPLEMENTATION_PLAN.md`)

## 1. Backend Inspection & Coordinated Additions
Inspected `backend/app/api/`, `backend/app/core/security.py`, `backend/app/agent/`, and `API_DESIGN.md`:
- **Existing Endpoints:**
  - `GET /api/health`
  - `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
  - `GET /api/addresses`, `POST /api/addresses`
  - `GET /api/restaurants`, `GET /api/restaurants/{id}`, `GET /api/restaurants/{id}/menu`, `GET /api/dishes/{id}`
  - `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{item_id}`, `DELETE /api/cart/items/{item_id}`, `DELETE /api/cart`
  - `POST /api/orders/preview`, `POST /api/orders/place`, `GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`
  - `POST /api/agent/sessions`, `GET /api/agent/sessions/{id}/messages`, `POST /api/agent/chat`
- **Coordinated Backend Additions (for Phase 6 requirements without duplicating logic):**
  1. **HttpOnly Cookie Auth:** `register` and `login` set an `HttpOnly; SameSite=Lax` cookie (`twiggy_access_token`); add `POST /api/auth/logout`; `get_current_user` and `/api/agent/*` accept either `Authorization: Bearer` or the `HttpOnly` cookie so the frontend never stores tokens in `localStorage`.
  2. **Profile Update & Session List:** Add `PATCH /api/auth/me` (update `full_name`, `default_city`, `diet_preference`, `allergens`, `default_budget_inr`) and `GET /api/agent/sessions` (list user's conversations).
  3. **SSE Streaming Endpoint:** Add `POST /api/agent/stream` (`text/event-stream`) emitting `tool_started`, `tool_completed`, `cart_updated`, `order_preview`, `approval_required`, `order_placed`, `message_delta`, `error`, and `done`.

## 2. Frontend Architecture (`frontend/`)
- **Stack:** React 18+, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, Zustand (lightweight UI state: active session ID, preview modal state).
- **Design Direction:** Warm food-tech palette (terracotta `#D94E28`, cream `#FAF7F2`, charcoal `#1F1D1A`, sage `#2E6F40`), crisp typography, chat-first split workspace with persistent cart & order preview drawer, no purple/neon AI gradients.
- **Directory Structure:**
  - `src/types/` — Typed DTOs matching backend Pydantic schemas & SSE events
  - `src/services/` — `apiClient` (`credentials: 'include'`), auth, catalog, cart, orders, and SSE `streamAgentChat`
  - `src/stores/` — Zustand UI store (`activeSessionId`, `previewOrder`, `mobileCartOpen`)
  - `src/hooks/` — TanStack Query hooks (`useAuth`, `useCart`, `useOrders`, `useSessions`)
  - `src/components/layout/` — AppShell, Navbar, ProtectedRoute
  - `src/components/auth/` — LoginForm, SignupForm, ProfileForm
  - `src/components/chat/` — ChatWorkspace, MessageList, ToolActivityBar, ChatInput, SessionSidebar
  - `src/components/cart/` — CartPanel, CartItemRow
  - `src/components/orders/` — OrderPreviewModal (with `> ₹2,000` extra confirmation), OrderTimeline, OrderCard
  - `src/pages/` — LoginPage, SignupPage, ChatPage, ProfilePage, OrdersPage, OrderDetailPage
