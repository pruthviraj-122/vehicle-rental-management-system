# VeloRent — Vehicle Rental Management System (Cars & Bikes)

A full-stack web-based Vehicle Rental Management System built with **Python Flask**, **MySQL 8** (`mysql-connector-python`), **HTML5**, **CSS3**, and **Vanilla JavaScript**.

---

## Features

### Customer Module
- Secure customer registration and login (Flask sessions + Werkzeug scrypt password hashing).
- Browse cars and bikes with search, fuel type, transmission, sorting, and live date-availability filtering.
- View detailed vehicle specifications, security deposit, daily rate, and verified customer reviews.
- Live rental duration & total price calculation with frontend and backend date validation.
- Transactional vehicle booking that prevents overlapping reservations and blocks vehicles under `maintenance` or `inactive`.
- Customer dashboard to track booking history, cancel eligible bookings (`pending` / `confirmed`), view payment records, and submit reviews after completed rentals.

### Admin Module
- Role-protected administrator login and dashboard (`/admin`).
- Real-time KPIs: paid/pending/refunded revenue, booking status counts, fleet status, customer counts, and top-performing vehicles.
- Full vehicle CRUD (Add, Edit, Delete with referential-integrity protection).
- Booking management: approve, reject (auto-refunds paid bookings), mark active/picked up, and cancel.
- Return inspection workflow: record return timestamp, odometer, fuel level, condition, late/damage fees, and automatically mark major-damage vehicles for maintenance.
- Payment management (update status between `pending`, `paid`, `refunded`, `failed`) and customer account activation/deactivation.

---

## Project Structure

```text
Vehicle-Rental-System/
├── app.py                          # Flask entrypoint
├── config.py                       # Environment-based configuration
├── database.py                     # MySQL connection pool & atomic transaction manager
├── init_db.py                      # Helper to apply schema.sql and seed.sql
├── requirements.txt                # Python dependencies
├── .env.example                    # Environment variable template
├── database/
│   ├── schema.sql                  # Normalized MySQL 8 schema (6 tables)
│   └── seed.sql                    # Sample cars, bikes, users, booking, return, review
├── templates/                      # Jinja2 HTML templates (customer, admin, auth, base)
├── static/
│   ├── css/style.css
│   ├── js/
│   └── images/
├── app/
│   ├── __init__.py                 # App factory & error handlers
│   ├── auth.py                     # Password hashing & role-based decorators
│   ├── validators.py               # Input & date validation helpers
│   ├── services/
│   │   ├── vehicle_service.py
│   │   ├── booking_service.py
│   │   ├── payment_service.py
│   │   ├── return_service.py
│   │   ├── review_service.py
│   │   └── admin_service.py
│   └── routes/
│       ├── main_routes.py
│       ├── auth_routes.py
│       ├── customer_routes.py
│       └── admin_routes.py
└── tests/
    └── test_app.py
```

---

## Database Schema (`vehicle_rental_db`)

Normalized MySQL 8 schema using `InnoDB`, foreign keys, unique constraints, check constraints, and composite indexes across six core tables:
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

## Setup Instructions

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
Edit `.env` with your MySQL 8 credentials (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`) and a strong `SECRET_KEY`.

### 4. Initialize Database & Sample Data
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

### Sample Seed Accounts
| Role | Email | Password |
| --- | --- | --- |
| Admin | `admin@velorent.com` | `Admin@123` |
| Customer | `aarav@example.com` | `Customer@123` |
| Customer | `maya@example.com` | `Customer@123` |

---

## Running Tests
```bash
.venv/bin/pytest -v
```

---

## QA Audit & Testing Results

### Automated & Live Verification Performed
1. **Unit & Integration Test Suite (`.venv/bin/pytest -v` — 10 passed)** against [tests/test_app.py](tests/test_app.py) using a stateful in-memory MySQL connection/cursor double (`FakeConnection` / `FakeCursor`):
   - Customer registration, duplicate email/license rejection, Werkzeug `scrypt` password hashing, and inactive account login blocking (`403`).
   - Role-based authorization (`@login_required`, `@admin_required`), unauthenticated `401`/redirect checks, customer `403` blocks on admin endpoints, and mid-session deactivation revocation.
   - Vehicle CRUD (add, edit, status activate/deactivate, delete blocked with `409` when bookings exist) and car/bike category aggregation.
   - Search & filtering validation (invalid `max_rate`, half-specified date ranges, parameterized SQL injection strings).
   - Transactional booking creation, `maintenance`/`inactive` blocking, overlapping date prevention (`409` + rollback), inclusive day/rate calculations, and booking cancellation with automatic `paid` -> `refunded` updates.
   - Admin booking approval/rejection, booking details modal endpoint, customer booking history endpoint, payment status filtering, return inspection with automatic late-fee calculation (`1.25x` daily rate per overdue day) and `major_damage` -> `maintenance` transition, and completed-rental-only review submission.
2. **Static Consistency & Syntax Checks**:
   - Verified every `url_for()` call in `templates/**/*.html` resolves to a registered Flask endpoint.
   - Verified all 108 `document.getElementById(...)` references across `static/js/*.js` exist in the HTML templates.
   - Ran `python -m compileall -q app config.py database.py app.py init_db.py tests` (exit code 0).
3. **Live HTTP Server Smoke Check (`werkzeug.serving.make_server` on `127.0.0.1:5055`)**:
   - Verified live HTTP `200` responses for `/login`, `/register`, `/static/css/style.css`, `/static/js/admin.js`, `/static/images/car-sedan.jpg`, `/static/images/bike-sport.jpg`, `404` for unknown routes, `401` for unauthenticated `/api/bookings`, and graceful `503` JSON error when MySQL on `127.0.0.1:3306` is unreachable.

### Issues Found & Fixed During QA
- **`mysql-connector-python` Connection Error Handling**: C-extension connection failures (`errno 2003`) raise `DatabaseError` rather than `InterfaceError`; updated `handle_db_error` in `app/__init__.py` to return clean `503` responses for MySQL connection errnos (`2002`, `2003`, `2005`, `2006`, `2013`).
- **Mid-Session Account Revocation**: Updated `app/auth.py` decorators (`login_required`, `role_required`, `admin_required`) to verify active user status and role against the database on protected requests.
- **SQL & Input Validation Hardening**: Enforced `min_len=2` on `full_name` (matching MySQL `chk_users_full_name`), escaped `%` and `_` in `LIKE` search terms, validated finite positive `max_rate`, rejected single-sided date ranges, blocked `/\` open-redirect targets on login, and added client-side password-confirmation checks in `static/js/main.js`.

### Remaining Environment Limitations
- **Live MySQL 8 Server**: No MySQL 8 daemon is running in the current sandbox environment (`127.0.0.1:3306` connection refused), so `database/schema.sql`, `database/seed.sql`, `init_db.py`, and live `InnoDB` `SELECT ... FOR UPDATE` locks have not yet been executed against a live MySQL 8 server here.
- **Browser UI Execution**: Frontend templates, CSS breakpoints, and JS modules were verified via static DOM/endpoint checks and live HTTP serving; interactive browser rendering and client-side clicks were not executed in a live Chrome/Playwright session.
