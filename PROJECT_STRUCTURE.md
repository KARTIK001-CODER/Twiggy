# Twiggy Genie — Monorepo Project Structure (`PROJECT_STRUCTURE.md`)

> **Design Goal:** Keep the **Commerce API** domain logic completely decoupled from **LangGraph/Groq** and **MCP**, while allowing all Python services to share typed domain services, SQLAlchemy models, and schemas cleanly.

---

## 1. Repository Layout

```text
twiggy/
├── ARCHITECTURE.md
├── DATABASE_DESIGN.md
├── API_DESIGN.md
├── MCP_DESIGN.md
├── SECURITY.md
├── PROJECT_STRUCTURE.md
├── pyproject.toml                  # Root Python workspace config (uv / ruff / pytest)
├── .env.example                    # Environment variable template (no secrets)
├── twiggy_genie_v1/                # Supplied dataset (restaurants.json, dishes.json, intents.json)
├── packages/
│   └── core/                       # Shared deterministic domain & persistence package
│       ├── pyproject.toml
│       └── twiggy_core/
│           ├── config.py           # Settings (DB, JWT, safety limits)
│           ├── db/
│           │   ├── base.py         # SQLAlchemy Base & session factory
│           │   ├── models/         # users, addresses, carts, orders, catalog, audit_logs
│           │   └── migrations/     # Alembic migrations
│           ├── schemas/            # Shared Pydantic DTOs
│           ├── services/           # Pure business logic (Auth, Catalog, Cart, Order, Safety)
│           └── ingestion/          # Dataset loader (strictly mapped to supplied dataset)
├── apps/
│   ├── api/                        # FastAPI Commerce API + Genie Agent SSE server
│   │   ├── pyproject.toml
│   │   ├── app/
│   │   │   ├── main.py             # FastAPI entrypoint, CORS, rate-limit middleware
│   │   │   ├── deps.py             # JWT auth dependency -> current_user
│   │   │   ├── routers/            # auth, addresses, catalog, cart, orders, agent
│   │   │   └── agent/              # LangGraph + Groq orchestration & SSE streamer
│   │   │       ├── graph.py        # Bounded LangGraph state machine
│   │   │       ├── tools.py        # Agent tool wrappers calling twiggy_core.services
│   │   │       └── prompts.py      # System prompts (no business logic)
│   │   └── tests/
│   ├── mcp/                        # Official MCP Python SDK server
│   │   ├── pyproject.toml
│   │   ├── mcp_server/
│   │   │   ├── server.py           # MCP server setup (stdio + Streamable HTTP)
│   │   │   ├── auth.py             # Scoped token -> current_user resolution
│   │   │   └── tools.py            # The 8 required MCP tools delegating to twiggy_core
│   │   └── tests/
│   └── web/                        # React + TypeScript + Vite SPA
│       ├── package.json
│       ├── tsconfig.json
│       └── src/
│           ├── api/                # Typed REST client & SSE hook
│           ├── components/         # Catalog, Cart, OrderConfirmationModal, GenieChat
│           ├── pages/              # Login, Browse, CartCheckout, Orders
│           └── store/              # Auth & client state
└── infra/
    ├── docker-compose.yml          # PostgreSQL + API + MCP + Web for local dev
    └── Dockerfile.*                # Service-specific container builds
```

---

## 2. Dependency Boundaries

To guarantee that business logic stays independent of the LLM:
- `packages/core` (`twiggy_core`) **MUST NOT** import `langgraph`, `groq`, or `mcp`.
- `apps/api/app/routers` (Commerce API) calls `twiggy_core.services` directly.
- `apps/api/app/agent` (Genie Agent) calls `twiggy_core.services` with `current_user.id` from the authenticated SSE session—never bypassing service validation.
- `apps/mcp` calls `twiggy_core.services` (or the Commerce API over internal HTTP) with `current_user.id` from the authenticated MCP token.
- `apps/web` communicates **only** with `apps/api` (REST + SSE).
