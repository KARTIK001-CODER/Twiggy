# Twiggy Genie — Backend (Phase 1)

AI-powered food ordering platform foundation built with FastAPI, SQLAlchemy 2.0, Alembic, and Neon PostgreSQL.

## Setup

1. Create and activate the virtual environment:
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Configure environment variables:
   ```powershell
   Copy-Item .env.example .env
   ```
   Set `DATABASE_URL` in `backend/.env` to your Neon PostgreSQL connection string:
   ```env
   DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST/DBNAME?sslmode=require
   APP_ENV=development
   SECRET_KEY=your-secret-key
   ```

## Database Migrations

Run Alembic migrations from `backend/`:
```powershell
alembic upgrade head
```

## Dataset Import

Import the supplied `twiggy_genie_v1` dataset (`120` restaurants, `3,000` dishes) from JSON or CSV:
```powershell
python scripts/import_dataset.py --format json
# or
python scripts/import_dataset.py --format csv
```
The script is idempotent: re-running skips existing records and reports `imported`, `skipped`, and `failed` counts.

## Run API Server

```powershell
uvicorn app.main:app --reload
```

### Phase 2 Endpoints
- `GET /api/health` — API & Neon DB health check
- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me` — JWT authentication
- `GET /api/addresses`, `POST /api/addresses` — User delivery addresses (`lat`, `lng`)
- `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}` — SQL-filtered restaurant discovery & ETA
- `GET /api/restaurants/{restaurant_id}/menu`, `GET /api/dishes/{dish_id}` — Menu & dish browsing
- `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{item_id}`, `DELETE /api/cart/items/{item_id}`, `DELETE /api/cart` — Per-user cart with server-side pricing
- `POST /api/orders/preview`, `POST /api/orders/place` — Phase 3 safety-validated preview & atomic single-use confirmation order placement
- `POST /api/agent/sessions`, `GET /api/agent/sessions`, `GET /api/agent/sessions/{session_id}/messages`, `POST /api/agent/chat`, `POST /api/agent/stream` — Genie LangGraph AI agent + SSE streaming
- `POST /api/auth/logout`, `PATCH /api/auth/me` — HttpOnly cookie logout & profile updates

## Run Frontend (`frontend/`)

```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` (proxies `/api` to `http://127.0.0.1:8000`).

Frontend build & tests:
```powershell
npm run build
npm test
```
- `POST /api/eval/token` — Create an isolated evaluation user + profile and return a Bearer JWT
- `GET/POST/DELETE /mcp` — Remote Streamable HTTP MCP endpoint exposing all 8 tools (`Authorization: Bearer <token>`)

## Remote MCP Server (`/mcp`)

### 1. Obtain an Evaluation Token
```powershell
curl -X POST http://localhost:8000/api/eval/token `
  -H "Content-Type: application/json" `
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```
Response: `{"token": "<jwt_bearer_token>"}`

### 2. Connect with MCP Inspector
```powershell
npx @modelcontextprotocol/inspector
```
- **Transport Type:** `Streamable HTTP`
- **URL:** `http://localhost:8000/mcp`
- **Headers:** `Authorization: Bearer <token>`

### 3. Connect Claude Desktop / Cursor
Add to your MCP client configuration (`mcpServers`):
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "type": "streamable-http",
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer <token>"
      }
    }
  }
}
```

### 4. Exposed MCP Tools
1. `search_restaurants(city, cuisine, vegetarian, max_price, min_rating, max_eta, is_open, query, sort_by, page, page_size)`
2. `get_menu(restaurant_id, veg_type, jain_friendly, max_spice_level, exclude_allergens, max_price, query, page, page_size)`
3. `add_to_cart(dish_id, quantity, replace_cart=false)`
4. `view_cart()`
5. `preview_order(address_id=null, max_budget_inr=null)`
6. `place_order(confirmation_id, high_value_confirmed=false, idempotency_key=null)`
7. `track_order(order_id)`
8. `cancel_order(order_id)`

> **Order Lifecycle Simulator:** Placing an order (`POST /api/orders`) starts a background `asyncio` task that transitions `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` using `SIMULATOR_STEP_DELAY_SECONDS` (default `5.0`s).

## Run Tests

```powershell
pytest -v
```
Tests run against an isolated PostgreSQL schema (`test_twiggy_phase1`) so they do not affect `public` schema data.
