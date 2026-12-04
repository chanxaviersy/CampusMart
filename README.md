# CampusMart

A full-stack campus marketplace for buying and selling second-hand goods between students. Members publish listings, other members check out with a campus card balance, and buyers leave reviews once an order completes.

The service exposes a documented REST API built on FastAPI, with a relational schema covering accounts, listings, orders, and reviews, and a business layer that enforces ownership rules, an order state machine, and credit accounting.

## 繁體中文（香港）

CampusMart 是一個全堆疊的校園二手交易平台，讓學生之間可以直接買賣二手物。會員可以刊登二手貨，其他會員以校園卡餘額結帳，訂單完成後買家可以留下評價。

系統提供一份有完整文件的 REST API，建基於 FastAPI；資料庫範式涵蓋帳戶、刊登、訂單同評價；商業邏輯層則負責執行擁有權規則、訂單狀態機同埋校園卡 credit 記帳。

**主要功能**

- **刊登流程** —— 刊登、瀏覽（支援關鍵字、分類同價格篩選）、四種排序方式、分頁，同埋瀏覽次數統計。
- **結帳與計價** —— 多商品訂單、統一運費（設有免運費門檻），以及一個報價 API。
- **訂單狀態機** —— `待付款 → 已付款 → 已出貨 → 已完成`，另設取消流程，取消後自動退回校園卡 credit。
- **Credit 記帳** —— 付款時扣除餘額，取消時退回；資料庫層面強制結餘不可為負數。
- **評價** —— 只有完成過購買的會員可以評價，而且每位會員就同一件刊登只可評價一次。
- **數據分析** —— 賣家統計、供職員查閱的分類分析，以及供管理員查閱的全平台計數器。
- **身份認證** —— JWT bearer token，配備三級角色架構（學生、職員、管理員）。

**技術棧**

| 層面 | 採用方案 |
|---|---|
| API | FastAPI、Pydantic v2、Uvicorn |
| 資料 | SQLAlchemy 2.0（ORM），預設用 SQLite，可切換至 PostgreSQL |
| 認證 | PyJWT、PBKDF2-HMAC-SHA256 密碼雜湊 |
| 測試 | pytest、httpx、FastAPI `TestClient` |

**訂單狀態轉換**（所有轉換都在伺服器端驗證）

```text
   待付款 ──付款──▶ 已付款 ──出貨──▶ 已出貨 ──確認──▶ 已完成
      │                 │
      └──取消──▶ 已取消 ◀┘
```

只有待付款同已付款嘅訂單可以取消；已出貨之後就唔可以再取消。跳過任何一步、修改已完成嘅訂單，或者取消已出貨嘅訂單，API 都會回傳 `409 Conflict`。

## Highlights

- **Listing lifecycle** — publish, browse with keyword/category/price filters, four sort orders, pagination, and a view counter.
- **Checkout and pricing** — multi-item orders, a flat shipping fee with a free-shipping threshold, and a quote endpoint.
- **Order state machine** — `pending → paid → shipped → completed`, with cancellation and an automatic refund of campus card credit.
- **Credit accounting** — balances are debited on payment and refunded on cancellation; the database enforces a non-negative balance.
- **Reviews** — only members with a completed purchase may review, and each member may review a listing once.
- **Analytics** — seller statistics, category breakdowns for staff, and platform-wide counters for administrators.
- **Authentication** — JWT bearer tokens with a three-tier role model (student, staff, admin).

## Stack

| Layer | Choice |
|---|---|
| API | FastAPI, Pydantic v2, Uvicorn |
| Data | SQLAlchemy 2.0 (ORM), SQLite by default, PostgreSQL-ready |
| Auth | PyJWT, PBKDF2-HMAC-SHA256 password hashing |
| Tests | pytest, httpx, FastAPI `TestClient` |

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python -m scripts.seed        # optional: demo users, listings, and orders
uvicorn app.main:app --reload
```

The API is then served at http://127.0.0.1:8000 with interactive documentation at `/docs`.

### Try it end to end

```bash
# 1. Register
curl -X POST http://127.0.0.1:8000/api/v1/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.edu","username":"you","full_name":"Your Name",
       "password":"campus2024","campus_id":"CS2026"}'

# 2. Log in
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/v1/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"you","password":"campus2024"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')

# 3. Publish a listing
curl -X POST http://127.0.0.1:8000/api/v1/listings \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"title":"Linear Algebra Textbook","price":95.5,"category":"books","condition":"good"}'

# 4. Browse listings
curl "http://127.0.0.1:8000/api/v1/listings?category=books&sort=price_asc" \
  -H "Authorization: Bearer $TOKEN"
```

Seeded accounts all use the password `campus123` (`alice`, `bob`, `carol`, `dave`).

## Project structure

```
app/
├── main.py            # application factory, middleware, route registration
├── config.py          # environment-driven settings
├── database.py        # engine, session factory, schema helpers
├── models.py          # SQLAlchemy ORM models
├── schemas.py         # Pydantic request/response models and validation
├── security.py        # password hashing and JWT issuance
├── services.py        # business rules: checkout, orders, reviews, analytics
├── dependencies.py    # authentication and role guards
└── api/
    ├── auth.py        # registration, login, profiles
    ├── listings.py    # browse, publish, edit, delete
    ├── orders.py      # checkout, listing, status transitions
    ├── reviews.py     # review creation and listing feedback
    └── dashboard.py   # seller, staff, and admin analytics
scripts/
└── seed.py            # demo data generator
tests/
├── conftest.py        # fixtures: isolated database, test client, helpers
├── test_auth.py       # registration, login, token validation
├── test_listings.py   # publication, search, ownership rules
├── test_orders.py     # checkout, payments, transitions, reviews
└── test_security.py   # hashing and token primitives
```

## Data model

| Entity | Purpose | Key constraints |
|---|---|---|
| `users` | Marketplace members | Unique email and username; non-negative credit balance |
| `listings` | Items for sale | Non-negative price; belongs to a seller |
| `orders` | A purchase | Unique order number; non-negative total; belongs to a buyer |
| `order_items` | Lines within an order | Unique per order and listing; positive quantity |
| `reviews` | Ratings on a listing | Unique per listing and reviewer; rating between 1 and 5 |

Foreign keys are enforced with `ON DELETE CASCADE` on dependent rows, and check constraints protect the invariants that matter for financial correctness.

## Order lifecycle

```text
pending ──▶ paid ──▶ shipped ──▶ completed
   │         │
   └─────────┴──▶ cancelled   (refunds credit when cancelled after payment)
```

Transitions are validated server-side. Skipping a step, changing a completed order, or cancelling a shipped order returns `409 Conflict`.

## Testing

```bash
pytest                    # 24 tests
```

Each test runs against an isolated SQLite database that is dropped and recreated between cases, so ordering never affects results.

## Configuration

All settings are read from environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `CAMPUSMART_DATABASE_URL` | `sqlite:///data/campusmart.db` | Database connection string |
| `CAMPUSMART_JWT_SECRET` | development placeholder | Token signing key |

Set a strong `CAMPUSMART_JWT_SECRET` before deploying. The default is intentionally unsuitable for production.

## Notes and limitations

This is a self-contained backend service. It does not include a browser front end, image upload storage, or payment processing — orders settle against an internal campus card balance rather than a real payment gateway. The password hashing uses PBKDF2 from the standard library to keep the dependency list short; a production deployment would more likely use bcrypt or Argon2.

## License

MIT — see [LICENSE](LICENSE).
