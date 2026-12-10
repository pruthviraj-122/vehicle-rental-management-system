"""Automated unit and integration tests for VeloRent (using mocked MySQL connection layer)."""

from datetime import date, datetime, timedelta
from decimal import Decimal
import pytest

from app import create_app
from app.auth import hash_password
from app.validators import ValidationError, validate_rental_dates, validate_vehicle_payload
from config import TestingConfig


class FakeState:
    """In-memory relational state simulating vehicle_rental_db tables and transactions."""

    def __init__(self):
        self.users = [
            {
                "user_id": 1,
                "full_name": "Fleet Admin",
                "email": "admin@velorent.com",
                "phone": "+91-9800000001",
                "driver_license_no": "ADM-001",
                "password_hash": hash_password("Admin@123"),
                "role": "admin",
                "status": "active",
                "created_at": datetime.now(),
            },
            {
                "user_id": 2,
                "full_name": "Aarav Sharma",
                "email": "aarav@example.com",
                "phone": "+91-9876543210",
                "driver_license_no": "KA01-1234",
                "password_hash": hash_password("Customer@123"),
                "role": "customer",
                "status": "active",
                "created_at": datetime.now(),
            },
            {
                "user_id": 3,
                "full_name": "Inactive User",
                "email": "inactive@example.com",
                "phone": "+91-9876543299",
                "driver_license_no": "KA01-9999",
                "password_hash": hash_password("Customer@123"),
                "role": "customer",
                "status": "inactive",
                "created_at": datetime.now(),
            },
        ]
        self.vehicles = [
            {
                "vehicle_id": 1,
                "vehicle_type": "car",
                "brand": "Toyota",
                "model": "Camry Hybrid",
                "year": 2025,
                "registration_number": "KA-01-VR-1001",
                "category": "Sedan",
                "fuel_type": "hybrid",
                "transmission": "automatic",
                "seating_capacity": 5,
                "daily_rate": Decimal("85.00"),
                "security_deposit": Decimal("300.00"),
                "status": "available",
                "image_url": "/static/images/car-sedan.svg",
                "description": "Executive sedan",
            },
            {
                "vehicle_id": 2,
                "vehicle_type": "bike",
                "brand": "Yamaha",
                "model": "YZF-R3",
                "year": 2025,
                "registration_number": "KA-01-BK-2002",
                "category": "Sport",
                "fuel_type": "petrol",
                "transmission": "manual",
                "seating_capacity": 2,
                "daily_rate": Decimal("42.00"),
                "security_deposit": Decimal("175.00"),
                "status": "maintenance",
                "image_url": "/static/images/bike-sport.svg",
                "description": "In maintenance",
            },
        ]
        self.bookings = []
        self.payments = []
        self.returns = []
        self.reviews = []
        self.next_ids = {
            "users": 4,
            "vehicles": 3,
            "bookings": 1,
            "payments": 1,
            "returns": 1,
            "reviews": 1,
        }


class FakeCursor:
    """Parameterized query interpreter against FakeState for testing SQL logic & transactions."""

    def __init__(self, state):
        self.state = state
        self._results = []
        self.lastrowid = None

    def execute(self, sql, params=()):
        # Ensure all queries pass tuple/list parameters rather than unparameterized interpolation
        assert isinstance(params, (tuple, list)), "SQL parameters must be tuple or list"
        norm = " ".join(sql.strip().split())
        low = norm.lower()
        self._results = []
        self.lastrowid = None

        # Users
        if "from users where email = %s" in low:
            email = params[0]
            self._results = [dict(u) for u in self.state.users if u["email"] == email]
        elif "select user_id from users where driver_license_no = %s" in low:
            lic = params[0]
            self._results = [dict(u) for u in self.state.users if u["driver_license_no"] == lic]
        elif low.startswith("insert into users"):
            uid = self.state.next_ids["users"]
            self.state.next_ids["users"] += 1
            self.state.users.append(
                {
                    "user_id": uid,
                    "full_name": params[0],
                    "email": params[1],
                    "phone": params[2],
                    "driver_license_no": params[3],
                    "password_hash": params[4],
                    "role": "customer",
                    "status": "active",
                    "created_at": datetime.now(),
                }
            )
            self.lastrowid = uid
        elif "select user_id, role from users where user_id = %s" in low or "select user_id, role, status from users where user_id = %s" in low:
            uid = params[0]
            self._results = [dict(u) for u in self.state.users if u["user_id"] == uid]
        elif low.startswith("update users set status = %s where user_id = %s"):
            for u in self.state.users:
                if u["user_id"] == params[1]:
                    u["status"] = params[0]

        # Vehicles
        elif "from vehicles v left join reviews r" in low and "where v.vehicle_id = %s" in low:
            vid = params[0]
            for v in self.state.vehicles:
                if v["vehicle_id"] == vid:
                    revs = [r for r in self.state.reviews if r["vehicle_id"] == vid]
                    row = dict(v)
                    row["avg_rating"] = round(sum(r["rating"] for r in revs) / len(revs), 1) if revs else 0.0
                    row["review_count"] = len(revs)
                    self._results = [row]
        elif "from vehicles v left join reviews r" in low:
            rows = []
            for v in self.state.vehicles:
                if "v.status = 'available'" in low and v["status"] != "available":
                    continue
                revs = [r for r in self.state.reviews if r["vehicle_id"] == v["vehicle_id"]]
                row = dict(v)
                row["avg_rating"] = round(sum(r["rating"] for r in revs) / len(revs), 1) if revs else 0.0
                row["review_count"] = len(revs)
                rows.append(row)
            self._results = rows
        elif "from vehicles where vehicle_id = %s" in low:
            vid = params[0]
            self._results = [dict(v) for v in self.state.vehicles if v["vehicle_id"] == vid]
        elif low.startswith("insert into vehicles"):
            vid = self.state.next_ids["vehicles"]
            self.state.next_ids["vehicles"] += 1
            self.state.vehicles.append(
                {
                    "vehicle_id": vid,
                    "vehicle_type": params[0],
                    "brand": params[1],
                    "model": params[2],
                    "year": params[3],
                    "registration_number": params[4],
                    "category": params[5],
                    "fuel_type": params[6],
                    "transmission": params[7],
                    "seating_capacity": params[8],
                    "daily_rate": params[9],
                    "security_deposit": params[10],
                    "status": params[11],
                    "image_url": params[12],
                    "description": params[13],
                }
            )
            self.lastrowid = vid
        elif low.startswith("update vehicles set status = 'maintenance' where vehicle_id = %s"):
            for v in self.state.vehicles:
                if v["vehicle_id"] == params[0]:
                    v["status"] = "maintenance"
        elif low.startswith("update vehicles set status = %s where vehicle_id = %s"):
            for v in self.state.vehicles:
                if v["vehicle_id"] == params[1]:
                    v["status"] = params[0]
        elif "count(*) as vehicle_count" in low and "from vehicles" in low:
            groups = {}
            for v in self.state.vehicles:
                key = (v["vehicle_type"], v["category"])
                if key not in groups:
                    groups[key] = {"vehicle_type": key[0], "category": key[1], "vehicle_count": 0, "available_count": 0}
                groups[key]["vehicle_count"] += 1
                if v["status"] == "available":
                    groups[key]["available_count"] += 1
            self._results = list(groups.values())
        elif low.startswith("update vehicles set vehicle_type = %s"):
            vid = params[14]
            for v in self.state.vehicles:
                if v["vehicle_id"] == vid:
                    v.update(
                        {
                            "vehicle_type": params[0],
                            "brand": params[1],
                            "model": params[2],
                            "year": params[3],
                            "registration_number": params[4],
                            "category": params[5],
                            "fuel_type": params[6],
                            "transmission": params[7],
                            "seating_capacity": params[8],
                            "daily_rate": params[9],
                            "security_deposit": params[10],
                            "status": params[11],
                            "image_url": params[12],
                            "description": params[13],
                        }
                    )
        elif low.startswith("delete from vehicles where vehicle_id = %s"):
            self.state.vehicles = [v for v in self.state.vehicles if v["vehicle_id"] != params[0]]

        # Admin stats & lists
        elif "as total_vehicles" in low and "from vehicles" in low:
            self._results = [
                {
                    "total_vehicles": len(self.state.vehicles),
                    "total_cars": sum(1 for v in self.state.vehicles if v["vehicle_type"] == "car"),
                    "total_bikes": sum(1 for v in self.state.vehicles if v["vehicle_type"] == "bike"),
                    "available_vehicles": sum(1 for v in self.state.vehicles if v["status"] == "available"),
                    "maintenance_vehicles": sum(1 for v in self.state.vehicles if v["status"] == "maintenance"),
                }
            ]
        elif "as total_customers" in low and "from users" in low:
            custs = [u for u in self.state.users if u["role"] == "customer"]
            self._results = [
                {
                    "total_customers": len(custs),
                    "active_customers": sum(1 for u in custs if u["status"] == "active"),
                }
            ]
        elif "as total_bookings" in low and "from bookings" in low:
            self._results = [
                {
                    "total_bookings": len(self.state.bookings),
                    "pending_bookings": sum(1 for b in self.state.bookings if b["booking_status"] == "pending"),
                    "confirmed_bookings": sum(1 for b in self.state.bookings if b["booking_status"] == "confirmed"),
                    "active_bookings": sum(1 for b in self.state.bookings if b["booking_status"] == "active"),
                    "completed_bookings": sum(1 for b in self.state.bookings if b["booking_status"] == "completed"),
                    "cancelled_bookings": sum(1 for b in self.state.bookings if b["booking_status"] == "cancelled"),
                    "rejected_bookings": sum(1 for b in self.state.bookings if b["booking_status"] == "rejected"),
                }
            ]
        elif "as total_revenue" in low and "from payments" in low:
            self._results = [
                {
                    "total_revenue": sum(p["amount"] for p in self.state.payments if p["payment_status"] == "paid"),
                    "pending_revenue": sum(p["amount"] for p in self.state.payments if p["payment_status"] == "pending"),
                    "refunded_amount": sum(p["amount"] for p in self.state.payments if p["payment_status"] == "refunded"),
                }
            ]
        elif "count(b.booking_id) as booking_count" in low:
            self._results = []
        elif "from users u left join bookings b" in low:
            self._results = [
                {
                    "user_id": u["user_id"],
                    "full_name": u["full_name"],
                    "email": u["email"],
                    "phone": u["phone"],
                    "driver_license_no": u["driver_license_no"],
                    "status": u["status"],
                    "created_at": u["created_at"],
                    "total_bookings": sum(1 for b in self.state.bookings if b["user_id"] == u["user_id"]),
                    "total_spent": sum(
                        p["amount"] for p in self.state.payments if p["user_id"] == u["user_id"] and p["payment_status"] == "paid"
                    ),
                }
                for u in self.state.users
                if u["role"] == "customer"
            ]
        elif "from payments p join bookings b" in low and "where p.user_id = %s" in low:
            uid = params[0]
            rows = []
            for p in self.state.payments:
                if p["user_id"] == uid:
                    b = next(x for x in self.state.bookings if x["booking_id"] == p["booking_id"])
                    v = next(x for x in self.state.vehicles if x["vehicle_id"] == b["vehicle_id"])
                    row = dict(p)
                    row.update(
                        {
                            "start_date": b["start_date"],
                            "end_date": b["end_date"],
                            "booking_status": b["booking_status"],
                            "brand": v["brand"],
                            "model": v["model"],
                            "vehicle_type": v["vehicle_type"],
                            "registration_number": v["registration_number"],
                        }
                    )
                    rows.append(row)
            self._results = rows
        elif "from payments p join users u" in low:
            status_filter = params[0] if params else None
            self._results = [
                {
                    **p,
                    "customer_name": next(u["full_name"] for u in self.state.users if u["user_id"] == p["user_id"]),
                    "customer_email": next(u["email"] for u in self.state.users if u["user_id"] == p["user_id"]),
                    "start_date": next(b["start_date"] for b in self.state.bookings if b["booking_id"] == p["booking_id"]),
                    "end_date": next(b["end_date"] for b in self.state.bookings if b["booking_id"] == p["booking_id"]),
                    "booking_status": next(b["booking_status"] for b in self.state.bookings if b["booking_id"] == p["booking_id"]),
                    "brand": "Toyota",
                    "model": "Camry Hybrid",
                    "registration_number": "KA-01-VR-1001",
                }
                for p in self.state.payments
                if not status_filter or p["payment_status"] == status_filter
            ]
        elif "from `returns` ret join users adm" in low and "where ret.booking_id = %s" in low:
            bid = params[0]
            self._results = [
                {**r, "processed_by_name": "Fleet Admin"}
                for r in self.state.returns
                if r["booking_id"] == bid
            ]
        elif "from `returns` ret join bookings b" in low:
            self._results = [
                {
                    **r,
                    "user_id": next(b["user_id"] for b in self.state.bookings if b["booking_id"] == r["booking_id"]),
                    "vehicle_id": next(b["vehicle_id"] for b in self.state.bookings if b["booking_id"] == r["booking_id"]),
                    "start_date": next(b["start_date"] for b in self.state.bookings if b["booking_id"] == r["booking_id"]),
                    "end_date": next(b["end_date"] for b in self.state.bookings if b["booking_id"] == r["booking_id"]),
                    "total_amount": next(b["total_amount"] for b in self.state.bookings if b["booking_id"] == r["booking_id"]),
                    "customer_name": "Aarav Sharma",
                    "processed_by_name": "Fleet Admin",
                    "brand": "Toyota",
                    "model": "Camry Hybrid",
                    "registration_number": "KA-01-VR-1001",
                }
                for r in self.state.returns
            ]
        elif "from bookings b join users u on u.user_id = b.user_id" in low:
            rows = [
                {
                    **b,
                    "customer_name": next(u["full_name"] for u in self.state.users if u["user_id"] == b["user_id"]),
                    "customer_email": next(u["email"] for u in self.state.users if u["user_id"] == b["user_id"]),
                    "customer_phone": next(u["phone"] for u in self.state.users if u["user_id"] == b["user_id"]),
                    "driver_license_no": next(u["driver_license_no"] for u in self.state.users if u["user_id"] == b["user_id"]),
                    "vehicle_type": next(v["vehicle_type"] for v in self.state.vehicles if v["vehicle_id"] == b["vehicle_id"]),
                    "brand": next(v["brand"] for v in self.state.vehicles if v["vehicle_id"] == b["vehicle_id"]),
                    "model": next(v["model"] for v in self.state.vehicles if v["vehicle_id"] == b["vehicle_id"]),
                    "year": next(v["year"] for v in self.state.vehicles if v["vehicle_id"] == b["vehicle_id"]),
                    "category": next(v["category"] for v in self.state.vehicles if v["vehicle_id"] == b["vehicle_id"]),
                    "registration_number": next(v["registration_number"] for v in self.state.vehicles if v["vehicle_id"] == b["vehicle_id"]),
                    "vehicle_status": next(v["status"] for v in self.state.vehicles if v["vehicle_id"] == b["vehicle_id"]),
                    "security_deposit": next(v["security_deposit"] for v in self.state.vehicles if v["vehicle_id"] == b["vehicle_id"]),
                    "payment_status": "paid",
                    "payment_method": "card",
                    "return_id": None,
                    "actual_return_date": None,
                    "late_fee": None,
                    "damage_fee": None,
                }
                for b in self.state.bookings
            ]
            if "where b.booking_id = %s" in low:
                rows = [r for r in rows if r["booking_id"] == params[0]]
            elif "where b.booking_status = %s" in low:
                rows = [r for r in rows if r["booking_status"] == params[0]]
            self._results = rows
        elif "from bookings b join vehicles v on v.vehicle_id = b.vehicle_id join users u" in low:
            bid = params[0]
            self._results = [
                {
                    **b,
                    "brand": next(v["brand"] for v in self.state.vehicles if v["vehicle_id"] == b["vehicle_id"]),
                    "model": next(v["model"] for v in self.state.vehicles if v["vehicle_id"] == b["vehicle_id"]),
                    "customer_name": next(u["full_name"] for u in self.state.users if u["user_id"] == b["user_id"]),
                }
                for b in self.state.bookings
                if b["booking_id"] == bid
            ]
        elif "where user_id = %s and role = 'customer'" in low:
            self._results = [dict(u) for u in self.state.users if u["user_id"] == params[0] and u["role"] == "customer"]
        elif "select payment_id, amount, payment_method, payment_status, transaction_ref, paid_at, created_at from payments where booking_id = %s" in low:
            self._results = [dict(p) for p in self.state.payments if p["booking_id"] == params[0]]

        # Bookings & availability overlap queries
        elif "select count(*) as cnt from bookings where vehicle_id = %s" in low:
            vid = params[0]
            cnt = sum(1 for b in self.state.bookings if b["vehicle_id"] == vid)
            self._results = [{"cnt": cnt}]
        elif "from bookings where vehicle_id = %s and booking_id <> %s" in low:
            vid, bid, req_end, req_start = params
            self._results = [
                dict(b)
                for b in self.state.bookings
                if b["vehicle_id"] == vid
                and b["booking_id"] != bid
                and b["booking_status"] in ("confirmed", "active")
                and b["start_date"] <= req_end
                and b["end_date"] >= req_start
            ]
        elif "from bookings where vehicle_id = %s" in low and "start_date <= %s and end_date >= %s" in low:
            vid, req_end, req_start = params
            self._results = [
                dict(b)
                for b in self.state.bookings
                if b["vehicle_id"] == vid
                and b["booking_status"] in ("pending", "confirmed", "active")
                and b["start_date"] <= req_end
                and b["end_date"] >= req_start
            ]
        elif low.startswith("insert into bookings"):
            bid = self.state.next_ids["bookings"]
            self.state.next_ids["bookings"] += 1
            self.state.bookings.append(
                {
                    "booking_id": bid,
                    "user_id": params[0],
                    "vehicle_id": params[1],
                    "start_date": params[2],
                    "end_date": params[3],
                    "total_days": params[4],
                    "daily_rate_snapshot": params[5],
                    "total_amount": params[6],
                    "booking_status": "pending",
                    "pickup_location": params[7],
                    "notes": params[8],
                    "cancelled_at": None,
                    "cancellation_reason": None,
                    "created_at": datetime.now(),
                }
            )
            self.lastrowid = bid
        elif "from bookings b join vehicles v on v.vehicle_id = b.vehicle_id where b.booking_id = %s" in low:
            bid = params[0]
            for b in self.state.bookings:
                if b["booking_id"] == bid:
                    v = next(x for x in self.state.vehicles if x["vehicle_id"] == b["vehicle_id"])
                    row = dict(b)
                    row.update(
                        {
                            "vehicle_type": v["vehicle_type"],
                            "brand": v["brand"],
                            "model": v["model"],
                            "registration_number": v["registration_number"],
                            "category": v["category"],
                            "vehicle_status": v["status"],
                        }
                    )
                    self._results = [row]
        elif "select booking_id, user_id, booking_status from bookings where booking_id = %s" in low or "select booking_id, user_id, vehicle_id, booking_status from bookings where booking_id = %s" in low or "select booking_id, user_id, vehicle_id, end_date, daily_rate_snapshot, booking_status from bookings where booking_id = %s" in low:
            bid = params[0]
            self._results = [dict(b) for b in self.state.bookings if b["booking_id"] == bid]
        elif "where b.user_id = %s" in low and "from bookings b" in low:
            uid = params[0]
            rows = []
            for b in self.state.bookings:
                if b["user_id"] == uid:
                    v = next(x for x in self.state.vehicles if x["vehicle_id"] == b["vehicle_id"])
                    pay = next((p for p in self.state.payments if p["booking_id"] == b["booking_id"]), None)
                    rev = next((r for r in self.state.reviews if r["booking_id"] == b["booking_id"]), None)
                    ret = next((r for r in self.state.returns if r["booking_id"] == b["booking_id"]), None)
                    row = dict(b)
                    row.update(
                        {
                            "vehicle_type": v["vehicle_type"],
                            "brand": v["brand"],
                            "model": v["model"],
                            "registration_number": v["registration_number"],
                            "image_url": v["image_url"],
                            "category": v["category"],
                            "payment_status": pay["payment_status"] if pay else None,
                            "payment_method": pay["payment_method"] if pay else None,
                            "return_id": ret["return_id"] if ret else None,
                            "late_fee": ret["late_fee"] if ret else None,
                            "damage_fee": ret["damage_fee"] if ret else None,
                            "review_id": rev["review_id"] if rev else None,
                            "review_rating": rev["rating"] if rev else None,
                        }
                    )
                    rows.append(row)
            self._results = rows
        elif low.startswith("update bookings set booking_status = 'cancelled'"):
            reason, bid = params
            for b in self.state.bookings:
                if b["booking_id"] == bid:
                    b["booking_status"] = "cancelled"
                    b["cancelled_at"] = datetime.now()
                    b["cancellation_reason"] = reason
        elif low.startswith("update bookings set booking_status = 'confirmed'"):
            for b in self.state.bookings:
                if b["booking_id"] == params[0]:
                    b["booking_status"] = "confirmed"
        elif low.startswith("update bookings set booking_status = 'rejected'"):
            for b in self.state.bookings:
                if b["booking_id"] == params[1]:
                    b["booking_status"] = "rejected"
                    b["cancellation_reason"] = params[0]
        elif low.startswith("update bookings set booking_status = 'active'"):
            for b in self.state.bookings:
                if b["booking_id"] == params[0]:
                    b["booking_status"] = "active"
        elif low.startswith("update bookings set booking_status = 'completed'"):
            for b in self.state.bookings:
                if b["booking_id"] == params[0]:
                    b["booking_status"] = "completed"

        # Payments
        elif low.startswith("insert into payments"):
            pid = self.state.next_ids["payments"]
            self.state.next_ids["payments"] += 1
            self.state.payments.append(
                {
                    "payment_id": pid,
                    "booking_id": params[0],
                    "user_id": params[1],
                    "amount": params[2],
                    "payment_method": params[3],
                    "payment_status": params[4],
                    "transaction_ref": params[5],
                    "paid_at": None if params[4] == "pending" else datetime.now(),
                    "created_at": datetime.now(),
                }
            )
            self.lastrowid = pid
        elif low.startswith("update payments set payment_status = case"):
            bid = params[0]
            for p in self.state.payments:
                if p["booking_id"] == bid:
                    if p["payment_status"] == "paid":
                        p["payment_status"] = "refunded"
                    elif p["payment_status"] == "pending":
                        p["payment_status"] = "failed"
        elif low.startswith("update payments set payment_status = 'paid'") and "where booking_id = %s" in low:
            for p in self.state.payments:
                if p["booking_id"] == params[0] and p["payment_status"] == "pending":
                    p["payment_status"] = "paid"
                    p["paid_at"] = datetime.now()

        # Returns
        elif "select return_id from `returns` where booking_id = %s" in low:
            self._results = [dict(r) for r in self.state.returns if r["booking_id"] == params[0]]
        elif low.startswith("insert into `returns`"):
            rid = self.state.next_ids["returns"]
            self.state.next_ids["returns"] += 1
            self.state.returns.append(
                {
                    "return_id": rid,
                    "booking_id": params[0],
                    "processed_by": params[1],
                    "actual_return_date": params[2],
                    "odometer_reading": params[3],
                    "fuel_level": params[4],
                    "vehicle_condition": params[5],
                    "late_fee": params[6],
                    "damage_fee": params[7],
                    "remarks": params[8],
                }
            )
            self.lastrowid = rid

        # Reviews
        elif "select review_id from reviews where booking_id = %s" in low:
            self._results = [dict(r) for r in self.state.reviews if r["booking_id"] == params[0]]
        elif low.startswith("insert into reviews"):
            rid = self.state.next_ids["reviews"]
            self.state.next_ids["reviews"] += 1
            self.state.reviews.append(
                {
                    "review_id": rid,
                    "booking_id": params[0],
                    "user_id": params[1],
                    "vehicle_id": params[2],
                    "rating": params[3],
                    "comment": params[4],
                    "created_at": datetime.now(),
                }
            )
            self.lastrowid = rid
        elif "from reviews r join users u on u.user_id = r.user_id where r.vehicle_id = %s" in low:
            vid = params[0]
            self._results = [
                {
                    "review_id": r["review_id"],
                    "booking_id": r["booking_id"],
                    "rating": r["rating"],
                    "comment": r["comment"],
                    "created_at": r["created_at"],
                    "customer_name": next(u["full_name"] for u in self.state.users if u["user_id"] == r["user_id"]),
                }
                for r in self.state.reviews
                if r["vehicle_id"] == vid
            ]

    def fetchone(self):
        return self._results[0] if self._results else None

    def fetchall(self):
        return list(self._results)

    def close(self):
        pass


class FakeConnection:
    """Simulated MySQL connection with transaction commit/rollback snapshot semantics."""

    def __init__(self, state):
        self.state = state
        self._snapshot = None
        self.committed = False
        self.rolled_back = False

    def cursor(self, dictionary=True):
        return FakeCursor(self.state)

    def start_transaction(self):
        import copy

        self._snapshot = copy.deepcopy(
            (self.state.users, self.state.vehicles, self.state.bookings, self.state.payments, self.state.returns, self.state.reviews, self.state.next_ids)
        )

    def commit(self):
        self.committed = True
        self._snapshot = None

    def rollback(self):
        self.rolled_back = True
        if self._snapshot is not None:
            (
                self.state.users,
                self.state.vehicles,
                self.state.bookings,
                self.state.payments,
                self.state.returns,
                self.state.reviews,
                self.state.next_ids,
            ) = self._snapshot
            self._snapshot = None

    def close(self):
        pass


@pytest.fixture
def app_and_state(monkeypatch):
    state = FakeState()

    def fake_get_connection():
        return FakeConnection(state)

    monkeypatch.setattr("database.get_connection", fake_get_connection)
    app = create_app(TestingConfig)
    return app, state


@pytest.fixture
def client(app_and_state):
    app, _ = app_and_state
    return app.test_client()


def test_date_validation_rules():
    today = date.today()
    tomorrow = today + timedelta(days=1)
    yesterday = today - timedelta(days=1)

    s, e, days = validate_rental_dates(today.isoformat(), tomorrow.isoformat())
    assert s == today and e == tomorrow and days == 2

    with pytest.raises(ValidationError):
        validate_rental_dates(yesterday.isoformat(), today.isoformat())

    with pytest.raises(ValidationError):
        validate_rental_dates(tomorrow.isoformat(), today.isoformat())


def test_vehicle_payload_validation():
    valid = validate_vehicle_payload(
        {
            "vehicle_type": "bike",
            "brand": "Royal Enfield",
            "model": "Classic 350",
            "year": 2025,
            "registration_number": "ka-01-bk-9001",
            "category": "Cruiser",
            "fuel_type": "petrol",
            "transmission": "manual",
            "daily_rate": "35.50",
        }
    )
    assert valid["registration_number"] == "KA-01-BK-9001"
    assert valid["daily_rate"] == Decimal("35.50")

    with pytest.raises(ValidationError):
        validate_vehicle_payload({"vehicle_type": "truck", "brand": "X", "model": "Y"})


def test_public_pages_and_catalog(client, app_and_state):
    _, state = app_and_state
    # Add an available bike to verify both Cars Fleet and Bikes Fleet sections render
    state.vehicles.append(
        {
            "vehicle_id": 3,
            "vehicle_type": "bike",
            "brand": "BMW",
            "model": "G 310 GS",
            "year": 2024,
            "registration_number": "KA-01-BK-2003",
            "category": "Adventure",
            "fuel_type": "petrol",
            "transmission": "manual",
            "seating_capacity": 2,
            "daily_rate": Decimal("48.00"),
            "security_deposit": Decimal("200.00"),
            "status": "available",
            "image_url": "/static/images/bike-adventure.jpg",
            "description": "Adventure tourer",
        }
    )

    res = client.get("/")
    assert res.status_code == 200
    assert b"Cars Fleet" in res.data
    assert b"Bikes &amp; Scooters Fleet" in res.data
    assert b"Toyota Camry Hybrid" in res.data
    assert b"BMW G 310 GS" in res.data

    res_detail = client.get("/vehicles/1")
    assert res_detail.status_code == 200
    assert b"KA-01-VR-1001" in res_detail.data


def test_registration_login_and_rbac(client, app_and_state):
    _, state = app_and_state

    # Unauthenticated access protection
    assert client.get("/api/bookings").status_code == 401
    assert client.get("/api/admin/stats").status_code == 401
    assert client.get("/admin").status_code == 302

    # Register new customer (role escalation attempt must be ignored)
    reg = client.post(
        "/register",
        json={
            "full_name": "Priya Verma",
            "email": "priya@example.com",
            "phone": "+91-9811122233",
            "driver_license_no": "DL01-5555",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "role": "admin",
        },
    )
    assert reg.status_code == 201
    assert reg.get_json()["user"]["role"] == "customer"
    assert state.users[-1]["password_hash"] != "Password123!"

    # Customer cannot access admin routes
    assert client.get("/api/admin/vehicles").status_code == 403
    assert client.get("/admin").status_code == 302

    # Inactive user login blocked
    res_inactive = client.post(
        "/login",
        json={"email": "inactive@example.com", "password": "Customer@123"},
    )
    assert res_inactive.status_code == 403


def test_booking_transactions_overlap_maintenance_and_cancellation(client, app_and_state):
    _, state = app_and_state
    d1 = (date.today() + timedelta(days=2)).isoformat()
    d2 = (date.today() + timedelta(days=4)).isoformat()
    d3 = (date.today() + timedelta(days=3)).isoformat()
    d4 = (date.today() + timedelta(days=5)).isoformat()
    d5 = (date.today() + timedelta(days=6)).isoformat()
    d6 = (date.today() + timedelta(days=7)).isoformat()

    # Login as customer Aarav
    login = client.post("/login", json={"email": "aarav@example.com", "password": "Customer@123"})
    assert login.status_code == 200

    # Cannot book vehicle under maintenance (vehicle_id=2)
    maint = client.post(
        "/api/bookings",
        json={"vehicle_id": 2, "start_date": d1, "end_date": d2, "payment_method": "card"},
    )
    assert maint.status_code == 409

    # Book available car (vehicle_id=1): 3 days * $85 = $255
    booked = client.post(
        "/api/bookings",
        json={"vehicle_id": 1, "start_date": d1, "end_date": d2, "payment_method": "card"},
    )
    assert booked.status_code == 201
    booking_data = booked.get_json()["booking"]
    assert booking_data["total_days"] == 3
    assert booking_data["total_amount"] == 255.0
    assert booking_data["payment_status"] == "paid"

    # Overlapping booking must fail with 409 and not create partial booking/payment
    overlap = client.post(
        "/api/bookings",
        json={"vehicle_id": 1, "start_date": d3, "end_date": d4, "payment_method": "upi"},
    )
    assert overlap.status_code == 409
    assert len(state.bookings) == 1
    assert len(state.payments) == 1

    # Non-overlapping booking succeeds
    later = client.post(
        "/api/bookings",
        json={"vehicle_id": 1, "start_date": d5, "end_date": d6, "payment_method": "cash"},
    )
    assert later.status_code == 201
    assert later.get_json()["booking"]["payment_status"] == "pending"

    # Cancel first booking -> payment refunded
    cancel = client.post(
        f"/api/bookings/{booking_data['booking_id']}/cancel",
        json={"reason": "Trip postponed"},
    )
    assert cancel.status_code == 200
    assert state.bookings[0]["booking_status"] == "cancelled"
    assert state.payments[0]["payment_status"] == "refunded"


def test_admin_approval_return_maintenance_and_customer_review(client, app_and_state):
    _, state = app_and_state
    d1 = (date.today() + timedelta(days=1)).isoformat()
    d2 = (date.today() + timedelta(days=2)).isoformat()

    # Customer books vehicle 1
    client.post("/login", json={"email": "aarav@example.com", "password": "Customer@123"})
    res_book = client.post(
        "/api/bookings",
        json={"vehicle_id": 1, "start_date": d1, "end_date": d2, "payment_method": "cash"},
    )
    bid = res_book.get_json()["booking"]["booking_id"]

    # Cannot review before completion
    early_rev = client.post("/api/reviews", json={"booking_id": bid, "rating": 5, "comment": "Great"})
    assert early_rev.status_code == 409

    # Login as Admin
    client.post("/login", json={"email": "admin@velorent.com", "password": "Admin@123"})

    # Approve booking
    app_res = client.post(f"/api/admin/bookings/{bid}/action", json={"action": "approve"})
    assert app_res.status_code == 200
    assert state.bookings[0]["booking_status"] == "confirmed"

    # Cannot delete vehicle that has bookings
    del_res = client.delete("/api/admin/vehicles/1")
    assert del_res.status_code == 409

    # Process return with major damage -> marks booking completed, settles cash, adds fee payment, sets vehicle maintenance
    ret_res = client.post(
        f"/api/admin/returns/{bid}",
        json={
            "actual_return_date": f"{d2}T18:00",
            "odometer_reading": 21500,
            "fuel_level": "half",
            "vehicle_condition": "major_damage",
            "late_fee": "25.00",
            "damage_fee": "150.00",
            "remarks": "Front bumper scratch",
        },
    )
    assert ret_res.status_code == 201
    assert state.bookings[0]["booking_status"] == "completed"
    assert state.vehicles[0]["status"] == "maintenance"
    assert len(state.returns) == 1
    assert len(state.payments) == 2

    # Customer logs back in and submits review
    client.post("/login", json={"email": "aarav@example.com", "password": "Customer@123"})
    rev_res = client.post(
        "/api/reviews",
        json={"booking_id": bid, "rating": 4, "comment": "Smooth drive overall."},
    )
    assert rev_res.status_code == 201

    # Duplicate review blocked
    dup_rev = client.post(
        "/api/reviews",
        json={"booking_id": bid, "rating": 5, "comment": "Second try"},
    )
    assert dup_rev.status_code == 409


def test_admin_vehicle_crud_dashboards_and_rejection(client, app_and_state):
    _, state = app_and_state
    d1 = (date.today() + timedelta(days=3)).isoformat()
    d2 = (date.today() + timedelta(days=4)).isoformat()

    # Check availability endpoint publicly
    avail = client.get(f"/api/vehicles/1/availability?start_date={d1}&end_date={d2}")
    assert avail.status_code == 200
    assert avail.get_json()["available"] is True
    assert avail.get_json()["total_amount"] == 170.0

    # Customer creates booking and views customer dashboard, booking history, payment history + payments
    client.post("/login", json={"email": "aarav@example.com", "password": "Customer@123"})
    assert client.get("/dashboard").status_code == 200
    assert client.get("/bookings").status_code == 200
    assert client.get("/payments").status_code == 200
    res_book = client.post(
        "/api/bookings",
        json={"vehicle_id": 1, "start_date": d1, "end_date": d2, "payment_method": "upi"},
    )
    bid = res_book.get_json()["booking"]["booking_id"]
    assert len(client.get("/api/bookings").get_json()["bookings"]) == 1
    assert len(client.get("/api/payments").get_json()["payments"]) == 1

    # Admin logs in, views dashboard & stats, rejects booking (triggers refund), and manages vehicles
    client.post("/login", json={"email": "admin@velorent.com", "password": "Admin@123"})
    assert client.get("/admin").status_code == 200
    assert client.get("/api/admin/stats").status_code == 200
    assert len(client.get("/api/admin/bookings").get_json()["bookings"]) == 1
    assert len(client.get("/api/admin/customers").get_json()["customers"]) == 2
    assert len(client.get("/api/admin/payments").get_json()["payments"]) == 1
    assert client.get("/api/admin/returns").status_code == 200

    rej = client.post(
        f"/api/admin/bookings/{bid}/action",
        json={"action": "reject", "reason": "Driver license verification pending"},
    )
    assert rej.status_code == 200
    assert state.bookings[0]["booking_status"] == "rejected"
    assert state.payments[0]["payment_status"] == "refunded"

    # Admin adds, edits, and deletes a new vehicle
    created = client.post(
        "/api/admin/vehicles",
        json={
            "vehicle_type": "bike",
            "brand": "Ather",
            "model": "450X",
            "year": 2025,
            "registration_number": "KA-01-EV-7777",
            "category": "Electric Scooter",
            "fuel_type": "electric",
            "transmission": "automatic",
            "seating_capacity": 2,
            "daily_rate": "22.00",
            "security_deposit": "80.00",
            "status": "available",
        },
    )
    assert created.status_code == 201
    new_vid = created.get_json()["vehicle"]["vehicle_id"]

    updated = client.put(
        f"/api/admin/vehicles/{new_vid}",
        json={
            "vehicle_type": "bike",
            "brand": "Ather",
            "model": "450X Pro",
            "year": 2025,
            "registration_number": "KA-01-EV-7777",
            "category": "Electric Scooter",
            "fuel_type": "electric",
            "transmission": "automatic",
            "seating_capacity": 2,
            "daily_rate": "25.00",
            "security_deposit": "80.00",
            "status": "available",
        },
    )
    assert updated.status_code == 200
    assert updated.get_json()["vehicle"]["daily_rate"] == 25.0

    deleted = client.delete(f"/api/admin/vehicles/{new_vid}")
    assert deleted.status_code == 200


def test_single_resource_endpoints_and_error_handlers(client, app_and_state, monkeypatch):
    import mysql.connector

    d1 = (date.today() + timedelta(days=2)).isoformat()
    d2 = (date.today() + timedelta(days=3)).isoformat()

    # Vehicle reviews endpoint
    rev_list = client.get("/api/vehicles/1/reviews")
    assert rev_list.status_code == 200
    assert rev_list.get_json()["reviews"] == []

    # Malformed JSON payload returns 400 JSON
    bad_json = client.post("/login", data="{bad-json", content_type="application/json")
    assert bad_json.status_code == 400
    assert "error" in bad_json.get_json()

    # Customer single booking detail & ownership check
    client.post("/login", json={"email": "aarav@example.com", "password": "Customer@123"})
    res_book = client.post(
        "/api/bookings",
        json={"vehicle_id": 1, "start_date": d1, "end_date": d2, "payment_method": "card"},
    )
    bid = res_book.get_json()["booking"]["booking_id"]

    detail = client.get(f"/api/bookings/{bid}")
    assert detail.status_code == 200
    assert detail.get_json()["booking"]["booking_id"] == bid

    # Admin single vehicle lookup
    client.post("/login", json={"email": "admin@velorent.com", "password": "Admin@123"})
    veh = client.get("/api/admin/vehicles/1")
    assert veh.status_code == 200
    assert veh.get_json()["vehicle"]["registration_number"] == "KA-01-VR-1001"

    # Database InterfaceError returns clean 503 JSON without leaking secrets
    def broken_conn():
        raise mysql.connector.InterfaceError("Connection refused")

    monkeypatch.setattr("database.get_connection", broken_conn)
    app_obj, _ = app_and_state
    with app_obj.test_client() as fresh_client:
        err_res = fresh_client.get("/api/vehicles")
        assert err_res.status_code == 503
        assert "unavailable" in err_res.get_json()["error"].lower()


def test_complete_admin_dashboard_features(client, app_and_state):
    _, state = app_and_state
    d1 = (date.today() + timedelta(days=1)).isoformat()
    d2 = (date.today() + timedelta(days=2)).isoformat()
    late_return_dt = f"{(date.today() + timedelta(days=4)).isoformat()}T14:00"

    # Customer logs in and books vehicle 1 ($85/day)
    client.post("/login", json={"email": "aarav@example.com", "password": "Customer@123"})
    res_book = client.post(
        "/api/bookings",
        json={"vehicle_id": 1, "start_date": d1, "end_date": d2, "payment_method": "card"},
    )
    bid = res_book.get_json()["booking"]["booking_id"]

    # Customer cannot access new admin endpoints
    assert client.get("/api/admin/categories").status_code == 403
    assert client.get(f"/api/admin/bookings/{bid}").status_code == 403
    assert client.get("/api/admin/customers/2/bookings").status_code == 403
    assert client.patch("/api/admin/vehicles/1/status", json={"status": "inactive"}).status_code == 403

    # Admin logs in
    client.post("/login", json={"email": "admin@velorent.com", "password": "Admin@123"})

    # 1. Categories & Vehicle status toggle (deactivate / reactivate)
    cats = client.get("/api/admin/categories")
    assert cats.status_code == 200
    assert len(cats.get_json()["categories"]) >= 2

    deact = client.patch("/api/admin/vehicles/1/status", json={"status": "inactive"})
    assert deact.status_code == 200
    assert state.vehicles[0]["status"] == "inactive"
    react = client.patch("/api/admin/vehicles/1/status", json={"status": "available"})
    assert react.status_code == 200
    assert state.vehicles[0]["status"] == "available"

    # 2. Admin views booking details & approves booking
    bdet = client.get(f"/api/admin/bookings/{bid}")
    assert bdet.status_code == 200
    assert bdet.get_json()["booking"]["customer_email"] == "aarav@example.com"
    assert len(bdet.get_json()["payments"]) == 1

    assert client.post(f"/api/admin/bookings/{bid}/action", json={"action": "approve"}).status_code == 200

    # 3. Admin views customer booking history
    cb = client.get("/api/admin/customers/2/bookings")
    assert cb.status_code == 200
    assert len(cb.get_json()["bookings"]) == 1

    # 4. Admin filters payments by status
    paid_list = client.get("/api/admin/payments?status=paid")
    assert paid_list.status_code == 200
    assert len(paid_list.get_json()["payments"]) == 1
    pending_list = client.get("/api/admin/payments?status=pending")
    assert pending_list.status_code == 200
    assert len(pending_list.get_json()["payments"]) == 0

    # 5. Late fee preview & automatic late fee calculation (2 days late * $85 * 1.25 = $212.50)
    prev = client.get(f"/api/admin/returns/{bid}/preview?actual_return_date={late_return_dt}")
    assert prev.status_code == 200
    assert prev.get_json()["preview"]["late_days"] == 2
    assert prev.get_json()["preview"]["suggested_late_fee"] == 212.5

    ret = client.post(
        f"/api/admin/returns/{bid}",
        json={
            "actual_return_date": late_return_dt,
            "fuel_level": "full",
            "vehicle_condition": "good",
            "damage_fee": "0.00",
        },
    )
    assert ret.status_code == 201
    ret_data = ret.get_json()["return_record"]
    assert ret_data["late_days"] == 2
    assert ret_data["late_fee"] == 212.5
    assert state.bookings[0]["booking_status"] == "completed"


def test_qa_security_edge_cases_and_session_revocation(client, app_and_state):
    _, state = app_and_state

    # 1. Invalid filter inputs return 400
    assert client.get("/api/vehicles?max_rate=-50").status_code == 400
    assert client.get("/api/vehicles?start_date=2026-12-20").status_code == 400

    # 2. SQL injection attempt in search stays parameterized and safe
    sqli = client.get("/api/vehicles?search=' OR '1'='1")
    assert sqli.status_code == 200

    # 3. Open redirect attempt on login is neutralized
    login_redir = client.post(
        "/login",
        json={"email": "aarav@example.com", "password": "Customer@123", "next": "/\\evil.com"},
    )
    assert login_redir.status_code == 200
    assert login_redir.get_json()["redirect"] == "/dashboard"

    # 4. Short 1-char full_name rejected (matches chk_users_full_name)
    short_name = client.post(
        "/register",
        json={
            "full_name": "A",
            "email": "short@example.com",
            "phone": "+91-9999999999",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    assert short_name.status_code == 400

    # 5. Mid-session account deactivation immediately revokes access
    client.post("/login", json={"email": "aarav@example.com", "password": "Customer@123"})
    assert client.get("/api/bookings").status_code == 200
    state.users[1]["status"] = "inactive"
    assert client.get("/api/bookings").status_code == 401

