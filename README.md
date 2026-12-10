# VeloRent — Vehicle Rental Management System (Cars & Bikes)

A full-stack web-based Vehicle Rental Management System built with **Python Flask**, **MySQL 8** (`mysql-connector-python`), **HTML5**, **CSS3**, and **Vanilla JavaScript**.

---

## Features

### Customer Portal
- Secure customer registration and login (Flask sessions, Werkzeug `scrypt` password hashing, CSRF-protected forms, and active-account verification).
- Browse separate **Cars** and **Bikes & Scooters** fleets with keyword search, fuel type, transmission, maximum daily rate, sorting, and live date-availability filtering.
- View detailed vehicle specifications, refundable security deposit, daily rate, and verified customer reviews.
- Live rental duration & total price calculation with past-date rejection, loading indicators, and inline availability checks.
- Transactional vehicle booking (`SELECT ... FOR UPDATE` row locking) that prevents overlapping reservations and blocks vehicles in `maintenance` or `inactive` status.
- Customer dashboard, booking history, and payment history pages with cancellation (auto-refunds paid bookings), status filtering, and post-completion vehicle ratings.

### Admin Console
- Role-protected administrator dashboard (`/admin`) with real-time KPIs: paid/pending/refunded revenue, booking status counts, fleet breakdown, customer counts, and top-performing vehicles.
- Full vehicle & category management (Add, Edit, Activate/Deactivate, Delete with referential-integrity protection, debounced search).
- Booking lifecycle management: approve (with payment verification), reject (auto-refunds paid bookings via in-page confirmation modal), mark active/picked up, and cancel.
- Return inspection workflow: record return timestamp, odometer reading, fuel level, condition, automatic late-fee calculation (`1.25x` daily rate per overdue day), damage fees, and automatic `major_damage` -> `maintenance` status updates.
- Payment management (`pending`, `paid`, `refunded`, `failed`) and customer account activation/deactivation with per-customer booking history inspection.

---

## Features & Screenshots

| Screen | Route | Highlights |
| --- | --- | --- |
| **Fleet Catalog & Date Search** | `/` | Hero availability search, separate Cars & Bikes sections, multi-criteria filters, loading indicators, and deposit/daily rate cards. |
| **Vehicle Detail & Booking** | `/vehicles/<id>` | Full spec sheet, verified reviews, sticky booking form with live availability check and inclusive-day price breakdown. |
| **Customer Dashboard & History** | `/dashboard`, `/bookings`, `/payments` | KPI summary cards, booking cancellation modal, review modal, and payment transaction ledger. |
| **Admin Operations Dashboard** | `/admin` | 6 KPI cards, tabbed management (Bookings, Vehicles, Returns, Payments, Customers, Fleet Statistics), and in-page action modals. |

> _Note: Capture and place live UI screenshots under `docs/screenshots/` (for example `catalog.png`, `vehicle-detail.png`, `customer-dashboard.png`, `admin-dashboard.png`) if hosting visual previews in GitHub._

---

## Project Architecture

VeloRent follows a clean layered architecture separating HTTP routing, input validation, business transactions, and database persistence:

```text
Browser (HTML5 / CSS3 / Vanilla JS)
        │  HTTP / JSON + X-CSRF-Token
        ▼
Flask App Factory (app/__init__.py)
  ├─ Security & Error Middleware (CSRF, headers, 400/404/405/500/503 handlers)
  └─ Blueprints (app/routes/)
       ├─ main_routes.py       (Public catalog, vehicle detail, customer pages)
       ├─ auth_routes.py       (Login, register, logout, /api/auth/me)
       ├─ customer_routes.py   (Vehicle search/availability, bookings, payments, reviews APIs)
       └─ admin_routes.py      (Protected admin KPIs, CRUD, returns, payments, customers APIs)
        │
        ▼
Validation & Auth Layer (app/validators.py, app/auth.py)
        │
        ▼
Domain Services (app/services/)
  ├─ vehicle_service.py   ├─ booking_service.py   ├─ payment_service.py
  ├─ return_service.py    ├─ review_service.py    └─ admin_service.py
        │
        ▼
Database Layer (database.py) ──► MySQL 8 (InnoDB, Connection Pool, Atomic Transactions)
```

### Repository Structure

```text
Vehicle-Rental-System/
├── app.py                              # Flask entrypoint (debug disabled by default)
├── config.py                           # Environment-based config (requires SECRET_KEY outside testing)
├── database.py                         # MySQL 8 connection pool, read snapshot refresh, atomic transactions
├── init_db.py                          # Helper to apply schema.sql and seed.sql safely
├── Procfile                            # Gunicorn process entrypoint for Render / Railway
├── Dockerfile                          # Production container build (Python 3.12 + Gunicorn)
├── render.yaml                         # Render Blueprint deployment configuration
├── railway.json                        # Railway Nixpacks deployment configuration
├── requirements.txt                    # Python dependencies (including Gunicorn)
├── pytest.ini                          # Pytest configuration
├── .env.example                        # Environment variable template
├── .gitignore                          # Excludes .env, .venv/, caches, logs
├── database/
│   ├── schema.sql                      # Normalized MySQL 8 schema (6 InnoDB tables)
│   └── seed.sql                        # Sample cars, bikes, users, bookings, return, review
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── vehicle_detail.html
│   ├── login.html
│   ├── register.html
│   ├── error.html
│   ├── partials/
│   │   └── customer_modals.html        # Shared review & cancellation modals
│   ├── customer/
│   │   ├── dashboard.html
│   │   ├── bookings.html
│   │   └── payments.html
│   └── admin/
│       └── dashboard.html
├── static/
│   ├── css/style.css
│   ├── js/
│   │   ├── main.js                     # Toast, CSRF-aware fetch helper, modal/tab/loading helpers
│   │   ├── catalog.js
│   │   ├── vehicle_detail.js
│   │   ├── dashboard.js
│   │   └── admin.js
│   └── images/
├── app/
│   ├── __init__.py                     # App factory, CSRF check, security headers, error handlers
│   ├── auth.py                         # Password hashing, CSRF tokens, RBAC decorators
│   ├── validators.py                   # Input, date, decimal, boolean, and vehicle payload validation
│   ├── services/
│   │   ├── __init__.py
│   │   ├── vehicle_service.py
│   │   ├── booking_service.py
│   │   ├── payment_service.py
│   │   ├── return_service.py
│   │   ├── review_service.py
│   │   └── admin_service.py
│   └── routes/
│       ├── __init__.py                 # Shared request payload & default date helpers
│       ├── main_routes.py
│       ├── auth_routes.py
│       ├── customer_routes.py
│       └── admin_routes.py
└── tests/
    ├── test_app.py                     # Unit, API, RBAC, rollback, route & static consistency tests
    └── test_mysql_integration.py       # Live MySQL 8 constraint, FK, rollback & concurrency tests
```

---

## Database Schema (`vehicle_rental_db`)

Normalized MySQL 8 schema (3NF) using `InnoDB`, foreign keys (`ON DELETE RESTRICT` on financial/booking history, `ON DELETE CASCADE` on reviews), `CHECK` constraints, unique keys, and composite indexes across six tables:
1. `users` — customer and administrator accounts (`role`: `customer` / `admin`)
2. `vehicles` — cars and bikes (`vehicle_type`, `daily_rate`, `status`: `available` / `maintenance` / `inactive`)
3. `bookings` — rental reservations (`booking_status`: `pending`, `confirmed`, `active`, `completed`, `cancelled`, `rejected`)
4. `payments` — rental and fee transactions (`payment_method`, `payment_status`, `transaction_ref`)
5. `` `returns` `` — return inspections, odometer, fuel level, condition, late & damage fees
6. `reviews` — verified 1–5 star ratings linked to completed bookings (`UNIQUE(booking_id)`)

### Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ bookings : "places (user_id)"
    vehicles ||--o{ bookings : "reserved in (vehicle_id)"
    bookings ||--o{ payments : "paid via (booking_id)"
    users ||--o{ payments : "makes (user_id)"
    bookings ||--o| returns : "inspected on (booking_id)"
    users ||--o{ returns : "processed by admin (processed_by)"
    bookings ||--o| reviews : "rated once via (booking_id)"
    users ||--o{ reviews : "authors (user_id)"
    vehicles ||--o{ reviews : "receives (vehicle_id)"

    users {
        INT user_id PK
        VARCHAR full_name
        VARCHAR email UK
        VARCHAR phone
        VARCHAR driver_license_no UK
        VARCHAR password_hash
        ENUM role "customer, admin"
        ENUM status "active, inactive"
        TIMESTAMP created_at
        TIMESTAMP updated_at
    }

    vehicles {
        INT vehicle_id PK
        ENUM vehicle_type "car, bike"
        VARCHAR brand
        VARCHAR model
        SMALLINT year
        VARCHAR registration_number UK
        VARCHAR category
        ENUM fuel_type "petrol, diesel, electric, hybrid"
        ENUM transmission "manual, automatic"
        TINYINT seating_capacity
        DECIMAL daily_rate
        DECIMAL security_deposit
        ENUM status "available, maintenance, inactive"
        VARCHAR image_url
        TEXT description
        TIMESTAMP created_at
        TIMESTAMP updated_at
    }

    bookings {
        INT booking_id PK
        INT user_id FK
        INT vehicle_id FK
        DATE start_date
        DATE end_date
        INT total_days
        DECIMAL daily_rate_snapshot
        DECIMAL total_amount
        ENUM booking_status "pending, confirmed, active, completed, cancelled, rejected"
        VARCHAR pickup_location
        VARCHAR notes
        DATETIME cancelled_at
        VARCHAR cancellation_reason
        TIMESTAMP created_at
        TIMESTAMP updated_at
    }

    payments {
        INT payment_id PK
        INT booking_id FK
        INT user_id FK
        DECIMAL amount
        ENUM payment_method "card, upi, net_banking, cash"
        ENUM payment_status "pending, paid, refunded, failed"
        VARCHAR transaction_ref UK
        DATETIME paid_at
        TIMESTAMP created_at
        TIMESTAMP updated_at
    }

    returns {
        INT return_id PK
        INT booking_id FK,UK
        INT processed_by FK
        DATETIME actual_return_date
        INT odometer_reading
        ENUM fuel_level "empty, quarter, half, three_quarters, full"
        ENUM vehicle_condition "excellent, good, minor_damage, major_damage"
        DECIMAL late_fee
        DECIMAL damage_fee
        TEXT remarks
        TIMESTAMP created_at
    }

    reviews {
        INT review_id PK
        INT booking_id FK,UK
        INT user_id FK
        INT vehicle_id FK
        TINYINT rating "1 to 5"
        TEXT comment
        TIMESTAMP created_at
    }
```

---

## Installation & Setup Instructions

### 1. Prerequisites
- Python 3.10+
- MySQL Server 8.0+

### 2. Create Virtual Environment & Install Dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure Environment Variables
```bash
cp .env.example .env
```
Generate a strong random `SECRET_KEY` (required outside testing mode; minimum 16 characters):
```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```
Update `.env` with your `SECRET_KEY`, MySQL 8 credentials (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`), and keep `FLASK_DEBUG=false` in production.

### 4. Database Setup
Option A — Using MySQL CLI:
```bash
mysql -u root -p < database/schema.sql
mysql -u root -p < database/seed.sql
```

Option B — Using the Python helper:
```bash
python init_db.py
```

### 5. Run the Application
```bash
python app.py
```
Open `http://127.0.0.1:5000` in your browser.

For production WSGI serving locally:
```bash
gunicorn --bind 0.0.0.0:5000 --workers 2 --threads 4 "app:create_app()"
```

### Sample Seed Accounts
| Role | Email | Password |
| --- | --- | --- |
| Admin | `admin@velorent.com` | `Admin@123` |
| Customer | `aarav@example.com` | `Customer@123` |
| Customer | `maya@example.com` | `Customer@123` |

---

## Deployment Guide (Railway / Render / Docker)

The repository includes production deployment configs (`Procfile`, `Dockerfile`, `render.yaml`, `railway.json`, `requirements.txt` with `gunicorn`) and a `/health` liveness endpoint.

### Option A: Deploy on Railway (App + Managed MySQL 8)
1. Create a new Railway project from this GitHub repository and add a **MySQL** service in the same project.
2. In your Flask service **Variables**, add:
   - `SECRET_KEY` = random 32+ char secret (`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`)
   - `FLASK_DEBUG` = `false`
   - `SESSION_COOKIE_SECURE` = `true`
   - Reference or copy your MySQL service's `MYSQLHOST`, `MYSQLPORT`, `MYSQLUSER`, `MYSQLPASSWORD`, `MYSQLDATABASE` (or set `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`).
3. Railway automatically builds with Nixpacks and starts `gunicorn` via `railway.json` / `Procfile`.
4. Initialize the schema & sample data once against your Railway MySQL instance:
   ```bash
   python init_db.py
   ```

### Option B: Deploy on Render (`render.yaml` Blueprint)
1. Provision a MySQL 8 database (e.g., Aiven, AWS RDS, or Railway MySQL).
2. In Render, choose **New + -> Blueprint** and select this GitHub repository (reads `render.yaml`, auto-generates `SECRET_KEY`, and uses `/health` for health checks).
3. Enter `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, and `DB_NAME` in the Render environment prompt, then run `database/schema.sql` and `database/seed.sql` (or `python init_db.py`) against your MySQL 8 database.

### Option C: Docker
```bash
docker build -t velorent-web .
docker run -p 5000:5000 --env-file .env velorent-web
```

---

## Testing Instructions

### 1. Run Unit, API, Route, and Mocked Workflow Tests
```bash
.venv/bin/pytest -v
```

### 2. Run Live MySQL 8 Integration Tests
When a MySQL 8 server is running locally or remotely, set `TEST_DB_*` (or reuse `DB_*` from `.env`) and run `pytest`:
```bash
TEST_DB_HOST=127.0.0.1 TEST_DB_PORT=3306 TEST_DB_USER=root TEST_DB_PASSWORD=your_password .venv/bin/pytest -v tests/test_mysql_integration.py
```
If no MySQL 8 server is reachable, `tests/test_mysql_integration.py` skips explicitly with a diagnostic message instead of faking results.

### 3. Latest Executed Verification Results
- **Automated Suite (`.venv/bin/pytest -v`)**: **17 passed, 3 skipped** (`tests/test_app.py`: 17 passed using `FakeState` / `FakeCursor` / `FakeConnection`; `tests/test_mysql_integration.py`: 3 skipped because no live MySQL 8 server is running on `127.0.0.1:3306` in this environment).
- **Python Bytecode Compilation (`python3 -m compileall -q app config.py database.py app.py init_db.py tests`)**: Exit code 0.
- **Live HTTP Server Smoke Check (`werkzeug.serving.make_server` on `127.0.0.1:5056` with `SECRET_KEY` set)**: Verified HTTP `200` and security headers (`X-Content-Type-Options: nosniff`) on `/login`, `/register`, `/static/css/style.css`, `/static/js/admin.js`, and clean `503` response on `/api/vehicles` when MySQL is unreachable.
