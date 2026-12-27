# Twiggy Genie — MCP Server Design (`MCP_DESIGN.md`)

> **SDK:** Official MCP Python SDK (`mcp>=2.4.1`, `MCPServer` + Streamable HTTP)
> **Endpoint:** `/mcp` (`stateless_http=True`, `json_response=True`, Bearer JWT auth via `MCPAuthMiddleware`)
> **Role:** Thin, authenticated protocol adapter exposing Twiggy Genie capabilities to external AI assistants. Contains **zero** business logic; all calls delegate to `CatalogService`, `CartService`, `OrderService`, and `SafetyEngine`.

---

## 1. Transport, Authentication & Isolation

- **Supported Transport:**
  - `Streamable HTTP` mounted at `/mcp` inside FastAPI (`backend/app/mcp/server.py`, `backend/app/mcp/auth.py`).
- **User Identity Binding:**
  - `MCPAuthMiddleware` validates `Authorization: Bearer <jwt>` on every `/mcp` request (`401` on missing/invalid/expired, `403` if inactive) and binds `user_id` into a `contextvars.ContextVar`.
  - **Strict Schema Rule:** None of the 8 MCP tools accept `user_id` as an input parameter. An external AI assistant cannot read or mutate another user's cart or orders.
- **Exact Implemented Tool Names:**
  1. `search_restaurants`
  2. `get_menu`
  3. `add_to_cart`
  4. `view_cart`
  5. `preview_order`
  6. `place_order` (requires `confirmation_id` from `preview_order`; no bypass path)
  7. `track_order`
  8. `cancel_order`

---

## 2. The Eight Required MCP Tools

### Tool 1: `search_restaurants`
- **Purpose:** Search and filter restaurants from `twiggy_genie_v1`.
- **Inputs:**
  - `query` (`str`, optional): Search text against restaurant `name` or `cuisine`.
  - `city` (`str`, optional): Filter by city (`Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Chennai`, `Pune`).
  - `cuisine` (`str`, optional): Filter by cuisine.
  - `only_open` (`bool`, optional, default `true`): Filter by `is_open`.
  - `max_price_band` (`int`, optional, `1`–`4`): Filter by `price_band <= max_price_band`.
  - `min_rating` (`float`, optional): Filter by `rating >= min_rating`.
  - `limit` (`int`, optional, default `10`, max `25`).
- **Output:** List of matching restaurants (`id` e.g. `R001`, `name`, `city`, `cuisine`, `rating`, `open_hours`, `is_open`, `price_band`, `lat`, `lng`).

### Tool 2: `get_restaurant_menu`
- **Purpose:** Retrieve dishes for a specific restaurant (`R001`–`R120`).
- **Inputs:**
  - `restaurant_id` (`str`, required): Dataset restaurant ID (e.g., `"R001"`).
  - `veg_type` (`str`, optional): `"veg"`, `"egg"`, or `"nonveg"`.
  - `jain_friendly` (`bool`, optional): Filter Jain-friendly dishes.
  - `max_spice_level` (`int`, optional, `1`–`5`): Filter by `spice_level <= max_spice_level`.
  - `exclude_allergens` (`list[str]`, optional): Exclude dishes containing any listed allergen.
  - `max_price` (`int`, optional): Filter by `price <= max_price` (INR).
  - `query` (`str`, optional): Filter dish `name`.
- **Output:** Restaurant metadata (`id`, `name`, `is_open`, `open_hours`) and list of dishes (`id` e.g. `D0001`, `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens`, `price`, `prep_minutes`, `rating`).

### Tool 3: `get_cart`
- **Purpose:** Retrieve the authenticated user's active cart and backend-computed totals.
- **Inputs:** None (user derived from auth context).
- **Output:** `cart_id`, `restaurant_id`, list of items (`dish_id`, `name`, `quantity`, `unit_price_inr`, `line_total_inr`), `subtotal_inr`, `delivery_fee_inr`, `tax_inr`, `total_inr`, `estimated_eta_minutes`.

### Tool 4: `add_to_cart`
- **Purpose:** Add a dish (`D0001`–`D3000`) to the authenticated user's cart (or increment quantity).
- **Inputs:**
  - `dish_id` (`str`, required): Dataset dish ID (e.g., `"D0001"`).
  - `quantity` (`int`, required, `1 <= quantity <= 20`): Quantity to add.
  - `replace_cart` (`bool`, optional, default `false`): If `true`, clears existing items from a different restaurant before adding.
- **Backend Enforcement:** Rejects if restaurant has `is_open == false` (`RESTAURANT_CLOSED`), rejects/warns on user allergen conflict, enforces single-restaurant rule, and enforces quantity caps. Returns updated cart summary.

### Tool 5: `remove_from_cart`
- **Purpose:** Remove a dish or decrement its quantity in the authenticated user's cart.
- **Inputs:**
  - `dish_id` (`str`, required): Dataset dish ID (e.g., `"D0001"`).
  - `quantity` (`int`, optional): Amount to remove; if omitted or `>= current_quantity`, removes the line item completely.
- **Output:** Updated cart summary.

### Tool 6: `place_order`
- **Purpose:** **Phase 1 of checkout.** Converts the user's active cart into an order in `PENDING_CONFIRMATION` state. Does **not** finalize the order.
- **Inputs:**
  - `address_id` (`UUID`, optional): Delivery address ID owned by the user (falls back to user's default address if omitted).
  - `idempotency_key` (`str`, optional): Client-supplied key to prevent duplicate drafts on retry.
- **Backend Enforcement:**
  - Verifies non-empty cart and address ownership.
  - Computes authoritative totals and enforces max order value limits.
  - Snapshots items into `orders` (`status = PENDING_CONFIRMATION`) with a short-lived `confirmation_token` and `expires_at`.
- **Output:** `order_id`, `status: "PENDING_CONFIRMATION"`, itemized breakdown, `total_inr`, `estimated_eta_minutes`, `confirmation_token`, `expires_at`, and an instruction requiring explicit user confirmation before calling `confirm_order`.

### Tool 7: `confirm_order`
- **Purpose:** **Phase 2 of checkout.** Explicitly confirms a `PENDING_CONFIRMATION` order, transitioning it to `CONFIRMED`.
- **Inputs:**
  - `order_id` (`UUID`, required): Draft order ID.
  - `confirmation_token` (`str`, required): Token returned by `place_order`.
  - `idempotency_key` (`str`, optional): Retry-safe key.
- **Safety & Guardrails:**
  - Tool description explicitly instructs external AI assistants: *"ONLY call `confirm_order` after the user has explicitly reviewed the order summary and confirmed they want to place the order."*
  - Backend validates ownership (`order.user_id == current_user.id`), status (`PENDING_CONFIRMATION`), token match, and non-expiration.
- **Output:** `order_id`, `status: "CONFIRMED"`, `confirmed_at`, `total_inr`.

### Tool 8: `get_order_status`
- **Purpose:** Check the current lifecycle status and details of an order owned by the authenticated user.
- **Inputs:**
  - `order_id` (`UUID`, optional): Specific order ID. If omitted, returns the user's most recent orders (up to 5).
- **Output:** Order(s) with `order_id`, `status`, `restaurant_id`, itemized summary, `total_inr`, `estimated_eta_minutes`, and timestamps.

---

## 3. Prompt-Injection & Safety Rules for MCP

1. **No Unvalidated Parameters:** Prices, discounts, and `user_id` are never accepted as tool inputs.
2. **Untrusted Catalog Data:** Restaurant names and item descriptions from the dataset are returned as structured JSON data fields, never concatenated into system prompts.
3. **Human-in-the-Loop Confirmation:** `place_order` and `confirm_order` are strictly separated; `confirm_order` requires the short-lived `confirmation_token` and explicit user consent.
