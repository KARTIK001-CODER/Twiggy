# Twiggy Genie — API Design (`API_DESIGN.md`)

> **Scope:** Defines the REST Commerce API and the Server-Sent Events (SSE) Genie Agent endpoints. All business logic, pricing, and safety validations live exclusively in the backend Commerce API.

---

## 1. API Conventions & Authentication

- **Phase 1 & 2 Prefix:** `/api` (mounted in `backend/app/main.py`; future `/api/v1` versioning can wrap these routers).
- **Implemented Endpoints:**
  - `GET /api/health`
  - `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `PATCH /api/auth/me` (`HttpOnly` cookie `twiggy_access_token` + Bearer JWT)
  - `GET /api/agent/sessions`, `POST /api/agent/sessions`, `GET /api/agent/sessions/{session_id}/messages`, `POST /api/agent/chat`, `POST /api/agent/stream` (SSE: `tool_started`, `tool_completed`, `cart_updated`, `order_preview`, `approval_required`, `order_placed`, `message_delta`, `error`, `done`)
  - `GET /api/addresses`, `POST /api/addresses`
  - `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}` (supports `city`, `cuisine`, `vegetarian`, `max_price`, `min_rating`, `max_eta`, `is_open`, `q`, `lat`, `lng`, `sort_by`, `page`, `page_size`)
  - `GET /api/restaurants/{restaurant_id}/menu`, `GET /api/dishes/{dish_id}`
  - `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{item_id}`, `DELETE /api/cart/items/{item_id}`, `DELETE /api/cart`
  - `POST /api/eval/token` (automated evaluation token generator: creates isolated user + profile + address and returns `{"token": "..."}`)
  - `GET/POST/DELETE /mcp` (authenticated Streamable HTTP MCP endpoint)
  - `POST /api/orders/preview`, `POST /api/orders/place`, `POST /api/orders`, `GET /api/orders`, `GET /api/orders/{order_id}`, `POST /api/orders/{order_id}/cancel`
- **Phase 3 Safety Error Codes:** `DIETARY_RESTRICTION_VIOLATION` (`422`), `ALLERGEN_CONFLICT` (`422`), `ALLERGEN_METADATA_MISSING` (`422`), `BUDGET_EXCEEDED` (`422`), `HIGH_VALUE_CONFIRMATION_REQUIRED` (`409`), `INVALID_CONFIRMATION` (`404`), `CONFIRMATION_ALREADY_USED` (`409`), `CONFIRMATION_EXPIRED` (`410`), `CART_MODIFIED_AFTER_PREVIEW` (`409`).
- **Pricing & Error Codes:** `subtotal_inr`, `delivery_fee_inr` (₹30 flat when non-empty), `tax_inr` (5% rounded), `total_inr`. Common error codes: `NOT_AUTHENTICATED` (`401`), `INVALID_TOKEN` (`401`), `FORBIDDEN` (`403`), `RESTAURANT_NOT_FOUND` (`404`), `DISH_NOT_FOUND` (`404`), `CART_RESTAURANT_MISMATCH` (`409`), `RESTAURANT_CLOSED` (`409`), `ORDER_NOT_CANCELLABLE` (`409`).
- **Content Type:** `application/json` (except SSE streams: `text/event-stream`)
- **Authentication:** `Authorization: Bearer <JWT>` (or `HttpOnly` secure cookie). Every endpoint below (except `/auth/register`, `/auth/login`, and `/health`) requires a valid authenticated user.
- **Identity Rule:** `user_id` is **never** accepted in request bodies or query parameters; it is always extracted from the verified JWT.
- **Error Envelope:**
  ```json
  {
    "error": {
      "code": "CART_RESTAURANT_MISMATCH",
      "message": "Your cart already contains items from another restaurant.",
      "details": {}
    }
  }
  ```

---

## 2. Authentication & User Endpoints

| Method | Path | Description | Auth |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Create a new user account | Public |
| `POST` | `/api/v1/auth/login` | Authenticate and issue JWT | Public |
| `GET` | `/api/v1/auth/me` | Return current authenticated user profile | Required |
| `GET` | `/api/v1/addresses` | List delivery addresses for current user | Required |
| `POST` | `/api/v1/addresses` | Create a delivery address for current user | Required |

---

## 3. Catalog Endpoints (Backed by `twiggy_genie_v1`)

| Method | Path | Description | Auth |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/restaurants` | Search/filter restaurants (`q`, `city`, `cuisine`, `is_open`, `price_band`, `min_rating`, pagination) | Required |
| `GET` | `/api/v1/restaurants/{restaurant_id}` | Get restaurant details by ID (e.g., `R001`) | Required |
| `GET` | `/api/v1/restaurants/{restaurant_id}/menu` | List dishes for a restaurant (`veg_type`, `jain_friendly`, `max_spice_level`, `exclude_allergens`, `max_price`) | Required |

---

## 4. Cart Endpoints (Per-User Isolated)

| Method | Path | Description | Auth |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/cart` | Retrieve current user's cart with backend-computed totals | Required |
| `POST` | `/api/v1/cart/items` | Add dish (`dish_id` e.g. `D0001`, `quantity`, optional `replace_cart: bool`) | Required |
| `PATCH` | `/api/v1/cart/items/{dish_id}` | Update quantity (`0` removes item) | Required |
| `DELETE` | `/api/v1/cart/items/{dish_id}` | Remove item from cart | Required |
| `DELETE` | `/api/v1/cart` | Clear current user's cart | Required |

### Backend Cart Rules
- Validates `dish_id` exists and its parent restaurant has `is_open == true` (rejects with `409 Conflict` / `RESTAURANT_CLOSED` if closed).
- Checks dish `allergens` and `veg_type`/`jain_friendly` against the authenticated user's safety profile (returns structured warning/refusal if violated).
- Enforces single-restaurant cart policy (returns `409 Conflict` with `CART_RESTAURANT_MISMATCH` unless `replace_cart=true` is explicitly passed).
- Enforces per-item and total-cart quantity bounds (e.g., `1 <= quantity <= 20`).
- Recomputes `subtotal_inr`, `delivery_fee_inr`, `tax_inr`, `total_inr`, and `estimated_eta_minutes` on every read/mutation.

---

## 5. Order Lifecycle & Two-Phase Confirmation Endpoints

| Method | Path | Description | Auth |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/orders` | **Phase 1 (`place_order`):** Create order in `PENDING_CONFIRMATION` from active cart | Required |
| `POST` | `/api/v1/orders/{order_id}/confirm` | **Phase 2 (`confirm_order`):** Explicitly confirm `PENDING_CONFIRMATION` order | Required |
| `POST` | `/api/v1/orders/{order_id}/cancel` | Cancel an order (allowed in `PENDING_CONFIRMATION` or `CONFIRMED` before `PREPARING`) | Required |
| `GET` | `/api/v1/orders` | List current user's orders (paginated) | Required |
| `GET` | `/api/v1/orders/{order_id}` | Get order details & status (404/403 if not owned by user) | Required |

### Phase 1: `POST /api/v1/orders`
- **Headers:** `Idempotency-Key: <uuid>` (recommended/required for retry safety).
- **Body:** `{ "address_id": "uuid" }` (optional if user has a default address).
- **Behavior:**
  1. Validates non-empty cart and delivery address ownership (`address.user_id == current_user.id`).
  2. Validates order total against backend safety limits (e.g., max order cap).
  3. Snapshots `order_items` and prices into `orders` with `status = "PENDING_CONFIRMATION"`.
  4. Generates a short-lived `confirmation_token` (stored hashed) and `confirmation_expires_at` (e.g., +10 minutes).
  5. Returns `201 Created` with full itemized breakdown and `confirmation_token`.

### Phase 2: `POST /api/v1/orders/{order_id}/confirm`
- **Headers:** `Idempotency-Key: <uuid>`.
- **Body:** `{ "confirmation_token": "<token>" }`.
- **Behavior:**
  1. Verifies `order.user_id == current_user.id` and `order.status == "PENDING_CONFIRMATION"`.
  2. Verifies `confirmation_token` matches and `now() < confirmation_expires_at`.
  3. Atomically transitions `status` → `CONFIRMED`, sets `confirmed_at`, clears the user's active cart, and writes an `audit_logs` record.
  4. Returns `200 OK` with the confirmed order.

---

## 6. Genie Agent SSE Endpoints

| Method | Path | Description | Auth |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/agent/sessions` | Create a new conversational session for current user | Required |
| `GET` | `/api/v1/agent/sessions/{session_id}/messages` | Fetch message history for owned session | Required |
| `POST` | `/api/v1/agent/chat` | Stream Genie Agent response via **Server-Sent Events (SSE)** | Required |

### SSE Event Stream Contract (`POST /api/v1/agent/chat`)
Request body: `{ "session_id": "uuid", "message": "string" }`

Streamed SSE events (`event: <type>\ndata: <json>\n\n`):
- `token`: `{ "text": "..." }` — Incremental assistant text from Groq.
- `tool_start`: `{ "tool": "search_restaurants", "args": {...} }` — UI status indicator.
- `tool_result`: `{ "tool": "search_restaurants", "summary": {...} }` — Structured result for optional rich UI rendering.
- `confirmation_required`: `{ "order_id": "uuid", "confirmation_token": "...", "total_inr": 343, "estimated_eta_minutes": 24, "expires_at": "..." }` — Signals the React UI to render an explicit **Confirm Order** button/card.
- `error`: `{ "code": "...", "message": "..." }` — Graceful error notification.
- `done`: `{ "session_id": "uuid" }` — Stream completion marker.
