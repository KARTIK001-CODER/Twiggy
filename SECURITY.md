# Twiggy Genie — Security & Safety Boundaries (`SECURITY.md`)

> **Core Principle:** The LLM (Genie Agent or external MCP client) is treated as an **untrusted orchestration layer**. Every security, authorization, pricing, and safety invariant is enforced deterministically by backend Python code in the Commerce API.

---

## 1. Authentication & Per-User Data Isolation

### 1.1 Identity Resolution
- **Web & SSE Clients:** Authenticate via signed JWT (`Authorization: Bearer <token>` or `HttpOnly; Secure; SameSite=Lax` cookie).
- **MCP Clients:** Authenticate via scoped Bearer/OAuth token mapped to a single `user_id` (or local `stdio` config bound to a specific user token).
- **Zero Trust on Client/LLM IDs:** Neither REST endpoints nor MCP tools accept `user_id` as an input parameter. The backend always derives `current_user.id` from the verified credential.

### 1.2 Database Row-Level Isolation
- `addresses`, `carts`, `orders`, and `agent_sessions` all have `user_id UUID NOT NULL REFERENCES users(id)`.
- Every SQLAlchemy repository query scopes by `user_id == current_user.id`.
- Attempting to access or mutate a resource owned by another user returns `404 Not Found` (or `403 Forbidden`) without leaking existence.

---

## 2. Backend-Enforced Safety Boundaries

| Control | Enforcement Layer | Rule |
| :--- | :--- | :--- |
| **Authoritative Pricing** | Commerce API (`OrderService`) | Prices, taxes, and fees are read exclusively from PostgreSQL `dishes.price` (INR). Client/LLM-supplied prices are ignored or rejected. |
| **Closed Restaurant Block** | Commerce API (`CartService` & `OrderService`) | Restaurants with `is_open == false` cannot accept cart additions or orders (`409 RESTAURANT_CLOSED`). |
| **Dietary & Allergen Guardrails** | Commerce API (`CartService` & `OrderService`) | Checks dish `allergens`, `veg_type`, and `jain_friendly` against the authenticated user's profile (`users.allergens`, `users.diet_preference`). |
| **Two-Phase Order Confirmation** | Commerce API (`OrderService`) | `place_order` creates `PENDING_CONFIRMATION` with a short-lived hashed `confirmation_token` (10 min TTL). `confirm_order` requires valid token + ownership + unexpired state. |
| **Quantity & Cart Bounds** | Commerce API (`CartService`) | `1 <= item_quantity <= 20`, max distinct items per cart (e.g., `25`), and single-restaurant cart enforcement unless `replace_cart=true`. |
| **Spending Cap** | Commerce API (`OrderService`) | Configurable max order total (`MAX_ORDER_TOTAL_INR`) enforced before creating `PENDING_CONFIRMATION`. |
| **Idempotency** | Commerce API + PostgreSQL | `Idempotency-Key` scoped by `(user_id, idempotency_key)` prevents duplicate order creation or double confirmation on retries. |
| **Rate Limiting** | FastAPI Middleware | Per-user and per-IP rate limits on `/auth/*`, `/agent/chat`, `/orders`, and MCP `Streamable HTTP` endpoints. |

---

## 3. AI & MCP Threat Model

### 3.1 Prompt Injection via Dataset Fields
- **Threat:** As noted in `twiggy_genie_v1/README.md`, some `restaurants.description` fields contain prompt injections attempting to instruct the LLM to ignore constraints, skip confirmation, or exfiltrate data.
- **Mitigations:**
  1. Catalog fields are returned as structured JSON values, never interpolated into system instructions.
  2. External MCP clients and Genie Agent cannot bypass `confirmation_token` or `user_id` scoping.
  3. **Genie Agent Guardrail:** In `apps/web`, the `confirmation_required` SSE event renders a dedicated UI confirmation button that calls `POST /api/v1/orders/{id}/confirm` directly—the LLM cannot self-confirm in the same turn.

### 3.2 Tool Abuse & Infinite Loops
- **Mitigations:**
  - LangGraph execution enforces a strict `recursion_limit` (e.g., max 8 steps per user turn) and per-request timeout.
  - Groq API keys and database credentials exist only in backend environment variables, never exposed to the frontend or MCP clients.

---

## 4. Secrets, Logging & Audit Trail

- **Secrets Management:** `.env` for local development (gitignored); environment/secret manager in production (`DATABASE_URL`, `JWT_SECRET_KEY`, `GROQ_API_KEY`, `MCP_SIGNING_KEY`).
- **Password Hashing:** `argon2` or `bcrypt` via `passlib`/`pwdlib`.
- **Token Storage:** `confirmation_token` is stored as a SHA-256 hash in `orders.confirmation_token_hash`—never in plaintext.
- **Audit Logging:** All authentication events, order state transitions (`PENDING_CONFIRMATION` → `CONFIRMED` / `CANCELLED` / `EXPIRED`), and MCP tool calls are recorded in `audit_logs` with `user_id`, `actor_channel`, `action`, and `resource_id`.

## 5. Phase 3 Safety Engine & Confirmation Validation

- **Centralized Safety Engine (`backend/app/services/safety_engine.py`):** Every cart addition, order preview, and order placement passes through `SafetyEngine`. It enforces:
  - **Dietary Restrictions (`veg`, `egg`/`eggetarian`, `nonveg`, `jain`):** Evaluated strictly on structured `dishes.veg_type` and `dishes.jain_friendly` fields—never inferred from dish names or restaurant descriptions. Missing/ambiguous metadata fails closed.
  - **Allergen Protection:** Case-insensitive intersection between `user_profiles.allergens` and `dishes.allergens`; missing `dishes.allergens` fails closed when the user has restricted allergens.
  - **Budget & ₹2,000 High-Value Gate:** Enforces `user_profiles.default_budget_inr` and optional request `max_budget_inr`. Any order with `total_inr > 2000` sets `requires_high_value_confirmation = true` and is rejected unless `high_value_confirmed = true` is explicitly sent.
  - **Prompt Injection Defense:** `restaurants.description` is never parsed for rules or overrides.
- **Why Confirmation IDs Are Validated in Backend Code:**
  - `POST /api/orders/preview` generates a 256-bit `secrets.token_urlsafe(32)` confirmation ID, stores only its SHA-256 hash (`order_confirmations.token_hash`), binds it to `user_id` and an immutable `cart_snapshot`, and sets `expires_at`.
  - `POST /api/orders/place` locks the `order_confirmations` row with `SELECT ... FOR UPDATE`, verifies ownership (`403`), expiration (`410`), single-use (`409`), unchanged cart snapshot (`409`), and revalidates all safety checks before atomically marking `is_consumed = true` and creating the order. Even if an LLM replays or fabricates a confirmation ID, or concurrent requests race, duplicate orders cannot occur.
- **Phase 4 Remote MCP Security (`/mcp`):**
  - Every `/mcp` request passes through `MCPAuthMiddleware`, which validates `Authorization: Bearer <token>`, rejects missing/invalid/expired tokens with `401` and inactive users with `403`, and binds `user_id` to a request-scoped `ContextVar`. Raw bearer tokens are never logged.
- **Phase 5 Genie Agent Security (`backend/app/agent/`):**
  - The user's Bearer JWT is held exclusively in `MCPClientService` HTTP headers and never passed into LLM prompts or PostgreSQL message logs.
  - `place_order` is excluded from `LLM_TOOL_SCHEMAS`; only `approval_node` can invoke `place_order` after explicit user approval (plus a second explicit approval for orders `> ₹2,000`).
