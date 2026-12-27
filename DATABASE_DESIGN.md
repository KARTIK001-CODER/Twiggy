# Twiggy Genie — Database Design (`DATABASE_DESIGN.md`)

> **Dataset Alignment:** Schema updated to match the supplied `twiggy_genie_v1` dataset (`restaurants.json`, `dishes.json`, `intents.json`). Catalog IDs (`R001`–`R120`, `D0001`–`D3000`) are preserved as string primary keys as required by automated tests.

---

## 1. Entity-Relationship Overview

```mermaid
erDiagram
    USERS ||--o{ ADDRESSES : "owns"
    USERS ||--o| CARTS : "has active"
    USERS ||--o{ ORDERS : "places"
    USERS ||--o{ AGENT_SESSIONS : "initiates"

    RESTAURANTS ||--o{ DISHES : "offers"
    RESTAURANTS ||--o{ CARTS : "scoped to"
    RESTAURANTS ||--o{ ORDERS : "fulfilled by"

    CARTS ||--o{ CART_ITEMS : "contains"
    DISHES ||--o{ CART_ITEMS : "referenced by"

    ORDERS ||--o{ ORDER_ITEMS : "snapshots"
    DISHES ||--o{ ORDER_ITEMS : "sourced from"
    ADDRESSES ||--o{ ORDERS : "delivered to"

    AGENT_SESSIONS ||--o{ AGENT_MESSAGES : "logs"
```

---

## 2. Supplied Catalog Entities (`twiggy_genie_v1`)

### 2.1 `restaurants` (120 rows: `R001`–`R120`)
Seeded directly from `twiggy_genie_v1/restaurants.json`.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `VARCHAR(16)` | `PK, NOT NULL` | Preserved dataset ID (`R001`–`R120`) |
| `name` | `VARCHAR(255)` | `NOT NULL` | Restaurant name |
| `city` | `VARCHAR(100)` | `NOT NULL, INDEX` | Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune |
| `cuisine` | `VARCHAR(100)` | `NOT NULL, INDEX` | Cuisine category |
| `description` | `TEXT` | `NOT NULL` | **Untrusted data** (may contain prompt injections) |
| `lat` | `DOUBLE PRECISION` | `NOT NULL` | Latitude for delivery ETA calculation |
| `lng` | `DOUBLE PRECISION` | `NOT NULL` | Longitude for delivery ETA calculation |
| `rating` | `DOUBLE PRECISION` | `NOT NULL` | Restaurant rating |
| `open_hours` | `VARCHAR(32)` | `NOT NULL` | e.g., `"10:00-23:00"` |
| `is_open` | `BOOLEAN` | `NOT NULL` | **Closed (`false`) restaurants cannot accept orders** |
| `price_band` | `INTEGER` | `NOT NULL, CHECK (price_band BETWEEN 1 AND 4)` | Price tier `1`–`4` |

### 2.2 `dishes` (3,000 rows: `D0001`–`D3000`, 25 per restaurant)
Seeded directly from `twiggy_genie_v1/dishes.json`.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `VARCHAR(16)` | `PK, NOT NULL` | Preserved dataset ID (`D0001`–`D3000`) |
| `restaurant_id` | `VARCHAR(16)` | `FK -> restaurants.id, NOT NULL, INDEX` | Owning restaurant |
| `name` | `VARCHAR(255)` | `NOT NULL` | Dish name |
| `veg_type` | `VARCHAR(16)` | `NOT NULL, CHECK (veg_type IN ('veg','egg','nonveg'))` | Dietary classification |
| `jain_friendly` | `BOOLEAN` | `NOT NULL` | Whether dish is Jain-friendly |
| `spice_level` | `INTEGER` | `NOT NULL, CHECK (spice_level BETWEEN 0 AND 5)` | Spice scale `0`–`5` (`0` for non-spicy items) |
| `allergens` | `JSONB` | `NOT NULL, DEFAULT '[]'` | List of allergen strings (e.g., `["gluten", "tree_nut"]`) |
| `price` | `INTEGER` | `NOT NULL, CHECK (price >= 0)` | Authoritative price in **INR (rupees)** |
| `prep_minutes` | `INTEGER` | `NOT NULL, CHECK (prep_minutes >= 0)` | Preparation time in minutes (used in ETA) |
| `rating` | `DOUBLE PRECISION` | `NOT NULL` | Dish rating |

---

## 3. Core Platform & Transactional Entities

### 3.1 `users`
Stores authenticated platform users and their dietary/allergen safety profile (aligned with `intents.json` profiles).

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, NOT NULL` | Primary user identifier |
| `email` | `VARCHAR(255)` | `UNIQUE, NOT NULL` | Login identifier |
| `password_hash` | `VARCHAR(255)` | `NOT NULL` | Argon2/bcrypt hash |
| `full_name` | `VARCHAR(150)` | `NOT NULL` | Display name |
| `diet_preference` | `VARCHAR(16)` | `NULLABLE, CHECK (diet_preference IN ('veg','egg','nonveg','jain'))` | User dietary profile |
| `allergens` | `JSONB` | `NOT NULL, DEFAULT '[]'` | User allergen list (e.g., `["peanut"]`, `["shellfish"]`) |
| `default_city` | `VARCHAR(100)` | `NULLABLE` | Preferred city |
| `is_active` | `BOOLEAN` | `NOT NULL, DEFAULT true` | Account status |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Last update timestamp |

### 3.2 `addresses`
User-scoped delivery addresses including coordinates for ETA calculation (`prep_minutes + travel_minutes(restaurant.lat/lng, address.lat/lng)`).

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, NOT NULL` | Address ID |
| `user_id` | `UUID` | `FK -> users.id, NOT NULL` | Owner (enforces isolation) |
| `label` | `VARCHAR(50)` | `NOT NULL` | e.g., Home, Work |
| `address_line` | `TEXT` | `NOT NULL` | Street / building details |
| `city` | `VARCHAR(100)` | `NOT NULL` | City |
| `lat` | `DOUBLE PRECISION` | `NOT NULL` | Delivery latitude |
| `lng` | `DOUBLE PRECISION` | `NOT NULL` | Delivery longitude |
| `is_default` | `BOOLEAN` | `NOT NULL, DEFAULT false` | Default delivery address |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Creation timestamp |

### 3.3 `carts`
Represents a user's active shopping cart. Enforces **at most one active cart per user** and **single-restaurant scoping**.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, NOT NULL` | Cart ID |
| `user_id` | `UUID` | `FK -> users.id, UNIQUE, NOT NULL` | One active cart per user |
| `restaurant_id` | `VARCHAR(16)` | `FK -> restaurants.id, NULLABLE` | Null when cart is empty |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Last modification |

### 3.4 `cart_items`
Line items inside a user's cart. Prices are never stored as user-editable inputs; totals are computed from `dishes.price` at read/checkout time.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, NOT NULL` | Cart item ID |
| `cart_id` | `UUID` | `FK -> carts.id ON DELETE CASCADE, NOT NULL` | Parent cart |
| `dish_id` | `VARCHAR(16)` | `FK -> dishes.id, NOT NULL` | Referenced dish (`D0001`–`D3000`) |
| `quantity` | `INTEGER` | `NOT NULL, CHECK (quantity > 0)` | Enforced backend bounds |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Added timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Updated timestamp |
| *Unique Constraint* | `(cart_id, dish_id)` | `UNIQUE` | Prevents duplicate rows per dish |

### 3.5 `orders`
Represents a placed or confirmed order. Prices (in INR) and ETA are snapshotted by the backend at `place_order` time.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, NOT NULL` | Order ID |
| `user_id` | `UUID` | `FK -> users.id, NOT NULL` | Owner (enforces isolation) |
| `restaurant_id` | `VARCHAR(16)` | `FK -> restaurants.id, NOT NULL` | Fulfilling restaurant |
| `address_id` | `UUID` | `FK -> addresses.id, NULLABLE` | Delivery address reference |
| `status` | `VARCHAR(32)` | `NOT NULL` | `PENDING_CONFIRMATION`, `CONFIRMED`, `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`, `CANCELLED`, `EXPIRED` |
| `subtotal_inr` | `INTEGER` | `NOT NULL, CHECK (subtotal_inr >= 0)` | Backend-computed subtotal (rupees) |
| `delivery_fee_inr` | `INTEGER` | `NOT NULL, DEFAULT 0` | Backend-computed delivery fee |
| `tax_inr` | `INTEGER` | `NOT NULL, DEFAULT 0` | Backend-computed tax |
| `total_inr` | `INTEGER` | `NOT NULL, CHECK (total_inr >= 0)` | `subtotal + delivery_fee + tax` |
| `estimated_eta_minutes` | `INTEGER` | `NULLABLE` | `max(prep_minutes) + travel_minutes` |
| `confirmation_token_hash` | `VARCHAR(255)` | `NULLABLE` | Hashed short-lived token for two-phase confirm |
| `confirmation_expires_at` | `TIMESTAMPTZ` | `NULLABLE` | Expiration for `PENDING_CONFIRMATION` |
| `idempotency_key` | `VARCHAR(128)` | `NULLABLE` | Scoped unique with `user_id` |
| `confirmed_at` | `TIMESTAMPTZ` | `NULLABLE` | Timestamp of explicit confirmation |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Last state transition |

### 3.6 `order_items`
Immutable line-item snapshots for an order.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK, NOT NULL` | Order item ID |
| `order_id` | `UUID` | `FK -> orders.id ON DELETE CASCADE, NOT NULL` | Parent order |
| `dish_id` | `VARCHAR(16)` | `FK -> dishes.id, NOT NULL` | Original dish ID |
| `dish_name_snapshot` | `VARCHAR(255)` | `NOT NULL` | Name at order time |
| `unit_price_inr` | `INTEGER` | `NOT NULL, CHECK (unit_price_inr >= 0)` | Authoritative `dishes.price` at order time |
| `quantity` | `INTEGER` | `NOT NULL, CHECK (quantity > 0)` | Ordered quantity |
| `line_total_inr` | `INTEGER` | `NOT NULL, CHECK (line_total_inr >= 0)` | `unit_price_inr * quantity` |

### 3.7 `agent_sessions` & `agent_messages`
Tracks LangGraph conversational state and message history per authenticated user.
- **`agent_sessions`**: `id (UUID PK)`, `user_id (UUID FK -> users.id NOT NULL)`, `title (VARCHAR)`, `created_at`, `updated_at`.
- **`agent_messages`**: `id (UUID PK)`, `session_id (UUID FK -> agent_sessions.id NOT NULL)`, `role (VARCHAR: user | assistant | tool)`, `content (TEXT)`, `tool_calls_json (JSONB NULLABLE)`, `created_at`.

### 3.8 `audit_logs`
Append-only security and order-lifecycle audit trail (`id`, `user_id`, `actor_channel`, `action`, `resource_type`, `resource_id`, `metadata JSONB`, `created_at`).

---

## 4. Indexing & Isolation Strategy

- **Catalog Indexes:** `restaurants(city, cuisine, is_open)`, `dishes(restaurant_id, veg_type, jain_friendly, price)`, and GIN index on `dishes.allergens` for fast allergen exclusion queries.
- **Per-User Query Indexes:** Composite indexes on `(user_id, created_at DESC)` for `orders` and `agent_sessions`, and `UNIQUE (user_id)` on `carts`.
- **Idempotency Constraint:** `UNIQUE (user_id, idempotency_key)` on `orders` (where `idempotency_key IS NOT NULL`).
- **Row-Level Isolation:** Every SQLAlchemy repository method requires `user_id: UUID` and filters with `.where(Model.user_id == user_id)`.

## 5. Phase 1 Implementation & Operations

- **Models:** Implemented in `backend/app/models/` (`user.py`, `catalog.py`, `cart.py`, `order.py`, `conversation.py`), including `User`, `UserProfile`, `Address`, `Restaurant`, `Dish`, `Cart`, `CartItem`, `Order`, `OrderItem`, `OrderConfirmation`, `Conversation`, and `ConversationMessage`.
- **Migrations:** Managed via Alembic (`0001_initial_schema.py`, `0002_allow_spice_level_zero.py`, `0003_phase2_commerce.py`). Run `alembic upgrade head` from `backend/`.
- **Phase 2 Additions:** `orders.delivery_address_snapshot` (`JSONB`), `order_status_history` table (`id`, `order_id`, `from_status`, `to_status`, `note`, `changed_at`), and `PLACED` / `ACCEPTED` lifecycle states.
- **Dataset Seeding:** Run `python scripts/import_dataset.py --format json` (or `--format csv`) from `backend/`.
- **Testing:** Run `pytest -v` from `backend/` (uses isolated PostgreSQL schema `test_twiggy_phase1`).
