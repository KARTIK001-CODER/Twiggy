# Twiggy Genie — System Architecture (`ARCHITECTURE.md`)

> **Phase 5 Status:** Genie AI Agent (`backend/app/agent/`) is implemented using LangGraph + Groq (`ChatGroq`), PostgreSQL conversation persistence, deterministic approval gate (`approval_node`), and `MCPClientService` over `/mcp`.
> **Dataset Status:** Aligned with supplied `twiggy_genie_v1` dataset (`120` restaurants `R001`–`R120`, `3,000` dishes `D0001`–`D3000`, and `40` evaluation intents).

---

## 1. Architectural Vision & Core Principles

Twiggy Genie is an AI-powered food ordering platform supporting two conversational entry points—its native **Genie Agent** (React + LangGraph + Groq + SSE) and external AI assistants via the **Model Context Protocol (MCP)**—backed by a single deterministic **Commerce API** (FastAPI + PostgreSQL).

### Non-Negotiable Architectural Invariants
1. **LLM-Independent Business Logic:** All pricing, tax/fee calculation, cart state, restaurant consistency, inventory/availability checks, and order state transitions live exclusively in the Commerce API domain layer. The LLM never calculates totals, never mutates the database directly, and never bypasses validation.
2. **Backend-Enforced Safety & Confirmation:** Safety checks (spending caps, quantity limits, single-restaurant cart rules, and two-phase order confirmation) are enforced by deterministic backend code. An AI assistant cannot auto-confirm an order without explicit user confirmation.
3. **Strict Per-User Data Isolation:** Every cart, order, delivery address, and agent session belongs to an authenticated `user_id` derived solely from verified credentials (JWT or scoped MCP token)—never from request bodies or LLM tool arguments.
4. **Dataset Fidelity:** Catalog entities (`Restaurant`, `MenuItem`, etc.) will map 1:1 to the supplied dataset once provided. No synthetic or mock fields are invented.

---

## 2. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Clients["Client Surfaces"]
        WebUI["React + TypeScript SPA<br/>(Catalog, Cart, Checkout, Genie Chat)"]
        ExtAI["External AI Assistants<br/>(Claude Desktop, Cursor, etc.)"]
    end

    subgraph Edge["Protocol & Orchestration Layer"]
        SSE["Genie Agent Service<br/>(LangGraph + Groq + FastAPI SSE)"]
        MCP["Twiggy MCP Server<br/>(Official MCP Python SDK)"]
    end

    subgraph Core["Deterministic Core (Source of Truth)"]
        API["Commerce API<br/>(FastAPI + Pydantic)"]
        Domain["Domain Services & Safety Engine<br/>(Auth, Catalog, Cart, Order Lifecycle)"]
    end

    subgraph Data["Persistence Layer"]
        PG[("PostgreSQL<br/>(SQLAlchemy + Alembic)")]
    end

    WebUI -- "REST / JSON (JWT)" --> API
    WebUI -- "SSE Stream (JWT)" --> SSE
    ExtAI -- "MCP (stdio / Streamable HTTP + Bearer Token)" --> MCP

    SSE -- "Authenticated Internal Service / HTTP" --> Domain
    MCP -- "Authenticated Tool Calls (user_id from token)" --> Domain
    API --> Domain
    Domain --> PG
```

---

## 3. Component Responsibilities

### 3.1 React + TypeScript Frontend (`apps/web`)
- **Catalog & Cart UI:** Renders restaurant search results, menus, cart state, and order tracking from the Commerce API.
- **Genie Conversational UI:** Connects to the Genie Agent over **Server-Sent Events (SSE)** to stream assistant tokens, tool-call progress indicators, and structured UI cards (e.g., cart summary, order confirmation prompt).
- **Explicit Human Confirmation:** Renders an explicit confirmation action for `PENDING_CONFIRMATION` orders; confirmation is triggered by user interaction, never silently by the chat stream.

### 3.2 Commerce API (`apps/api`)
- **Technology:** FastAPI + Python + SQLAlchemy + PostgreSQL.
- **Responsibilities:**
  - User authentication (JWT issuance/validation) and per-user authorization.
  - Authoritative catalog queries against the ingested dataset in PostgreSQL.
  - Cart CRUD with backend validation (quantity bounds, single-restaurant constraint, item existence).
  - Order creation (`PENDING_CONFIRMATION`), price snapshotting, and explicit confirmation (`CONFIRMED`).
  - Order lifecycle state machine enforcement (`PENDING_CONFIRMATION` → `CONFIRMED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED` / `CANCELLED` / `EXPIRED`).
  - Idempotency, rate limiting, spending limits, and audit logging.
- **Boundary:** Has **zero** dependency on LangGraph, Groq, or MCP.

### 3.3 Genie Agent (`apps/agent` or `/agent` module)
- **Technology:** LangGraph + Groq LLM + FastAPI SSE.
- **Responsibilities:**
  - Interprets natural-language user requests (e.g., discovery, dietary queries based strictly on dataset fields, cart edits, checkout initiation).
  - Executes a bounded LangGraph state machine (`understand_intent` → `tool_execution` → `response_synthesis`) using the same domain operations exposed to the Commerce API.
  - Streams incremental events (`token`, `tool_start`, `tool_result`, `confirmation_required`, `error`, `done`) to the React frontend via SSE.
  - **Prohibited from:** Calculating prices, inventing menu items/fields, passing arbitrary `user_id` values, or auto-confirming orders.

### 3.4 MCP Server (`apps/mcp`)
- **Technology:** Official MCP Python SDK (`mcp`).
- **Responsibilities:**
  - Exposes the **8 required MCP tools** (`search_restaurants`, `get_restaurant_menu`, `get_cart`, `add_to_cart`, `remove_from_cart`, `place_order`, `confirm_order`, `get_order_status`) to external AI assistants.
  - Authenticates the caller via a scoped Bearer/OAuth token and binds `user_id` in the execution context.
  - Validates tool inputs with strict Pydantic schemas and delegates all execution to the Commerce API / Domain Services.
  - Returns structured, prompt-injection-hardened responses (clearly separating untrusted dataset text from system instructions).

---

## 4. Order Lifecycle & Two-Phase Confirmation Workflow

To prevent accidental or prompt-injected purchases, ordering is strictly **two-phase**:

```mermaid
stateDiagram-v2
    [*] --> CART: User adds items
    CART --> PENDING_CONFIRMATION: place_order / POST /orders
    PENDING_CONFIRMATION --> CONFIRMED: confirm_order (explicit user confirmation)
    PENDING_CONFIRMATION --> CANCELLED: User cancels
    PENDING_CONFIRMATION --> EXPIRED: Confirmation window elapsed
    CONFIRMED --> PREPARING: Restaurant accepts
    PREPARING --> OUT_FOR_DELIVERY: Courier picks up
    OUT_FOR_DELIVERY --> DELIVERED: Order completed
    CONFIRMED --> CANCELLED: User cancels (before PREPARING)
```

1. **Drafting (`place_order`):**
   - Validates cart is non-empty, all items exist in the dataset, and totals are within backend safety limits.
   - Snapshots item prices and computes authoritative subtotal, fees, and total in the backend.
   - Creates an `Order` in `PENDING_CONFIRMATION` state with a short-lived `confirmation_token` and `expires_at` (e.g., 10 minutes).
   - Returns the itemized summary and asks for explicit user confirmation.
2. **Confirmation (`confirm_order`):**
   - Requires `order_id` and `confirmation_token` (or explicit user confirmation action in the UI).
   - **Guardrail:** The Genie Agent and MCP server must pause and present the summary to the user before `confirm_order` is invoked. Backend rejects confirmation if the token is expired, invalid, or already used.
   - Atomically transitions the order to `CONFIRMED`, clears the active cart, and records an audit log entry.

---

## 5. Identified Architectural Risks & Mitigations

| Risk | Severity | Impact | Mitigation |
| :--- | :---: | :--- | :--- |
| **Missing Supplied Dataset** | **Resolved** | `twiggy_genie_v1` dataset is present (`R001`–`R120`, `D0001`–`D3000`). | Seed PostgreSQL directly from `restaurants.json` and `dishes.json` preserving exact string IDs. |
| **Closed Restaurant & Allergen Safety** | **High** | Ordering from `is_open: false` restaurants or dishes containing user allergens causes unsafe orders. | Enforce `is_open == true`, dietary/allergen checks, and ETA limits in backend `CartService`/`OrderService`. |
| **LLM Auto-Confirmation / Unintended Orders** | **High** | Agent or external MCP client places & confirms an order in one turn without user consent. | Enforce two-phase `PENDING_CONFIRMATION` → `CONFIRMED` state machine with a backend-issued `confirmation_token` and explicit UI/user confirmation gate. |
| **Cross-User Data Leakage (IDOR)** | **High** | Prompt injection tricks LLM into querying or modifying another user's cart/order. | Omit `user_id` from all MCP tool schemas and agent tool signatures; derive `user_id` exclusively from verified auth tokens in backend middleware. |
| **Price / Total Manipulation** | **High** | LLM hallucinates prices or applies unauthorized discounts. | Commerce API ignores any client/LLM-supplied prices; all totals are computed server-side from PostgreSQL records. |
| **Prompt Injection via Dataset Text** | **Medium** | Malicious instructions embedded in restaurant names or item descriptions hijack the agent. | Sanitize/delimit dataset strings in tool outputs and enforce all safety invariants in deterministic backend code. |
| **Duplicate Orders on Network Retry** | **Medium** | Retrying `place_order` or `confirm_order` creates duplicate charges/orders. | Require `Idempotency-Key` on mutating order endpoints and enforce unique constraints in PostgreSQL. |
| **Groq Rate Limits / Latency Spikes** | **Medium** | SSE chat degrades or times out during peak traffic. | Implement bounded LangGraph step limits, timeouts, graceful SSE error events, and circuit-breaking without affecting the Commerce API. |

---

## 6. Data Model Summary

- **Catalog (`twiggy_genie_v1`):** `restaurants` (`R001`–`R120`) and `dishes` (`D0001`–`D3000`, `price` in INR, `veg_type`, `jain_friendly`, `spice_level`, `allergens` JSONB, `prep_minutes`).
- **Identity & Safety:** `users`, `user_profiles` (`diet_preference`, `allergens` JSONB, `default_city`, `default_budget_inr`), and `addresses` (`lat`, `lng` for ETA).
- **Commerce & Transactions:** `carts` (unique `user_id`, single-restaurant scoped), `cart_items`, `orders` (authoritative INR totals, `delivery_address_snapshot`, `idempotency_key`), `order_items`, `order_confirmations` (SHA-256 `token_hash`, `cart_snapshot`, `is_consumed`, `expires_at`), and `order_status_history`.
- **Agent Persistence:** `conversations` and `conversation_messages` (`tool_calls_json` stores pending confirmation state).

---

## 7. Key Architectural Trade-offs

1. **Deterministic Safety & Approval Gate vs. Pure LLM Autonomy:**
   - *Choice:* `place_order` is excluded from LLM-callable tools (`LLM_TOOL_SCHEMAS`), and `SafetyEngine` + `approval_node` enforce dietary, allergen, budget, and `> ₹2,000` rules in Python/PostgreSQL.
   - *Trade-off:* Slightly more rigid approval phrasing in chat, in exchange for zero risk of prompt-injected or accidental orders.
2. **Stateless Streamable HTTP (`/mcp`) vs. Sticky Stateful MCP Sessions:**
   - *Choice:* Mounted `MCPServer.streamable_http_app(..., stateless_http=True, json_response=True)` with `MCPAuthMiddleware` (`ContextVar` per request).
   - *Trade-off:* Each tool call initializes cleanly without cross-request memory, making horizontal scaling and serverless/Render deployment reliable without session affinity.
3. **Same-Origin Vercel `/api/*` Proxy Rewrite vs. Cross-Origin Cookies:**
   - *Choice:* Added `/api/:path*` rewrite in `frontend/vercel.json` pointing to the Render backend.
   - *Trade-off:* Adds one lightweight proxy hop on Vercel, eliminating third-party cookie blocking in modern browsers for `HttpOnly` JWT cookies.
