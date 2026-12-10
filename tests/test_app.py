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
            idx = 0
            status_f = None
            if "v.status = %s" in low:
                status_f = params[idx]
                idx += 1
            vtype_f = None
            if "v.vehicle_type = %s" in low:
                vtype_f = params[idx]
                idx += 1
            cat_f = None
            if "lower(v.category) = %s" in low:
                cat_f = params[idx]
                idx += 1
            fuel_f = None
            if "v.fuel_type = %s" in low:
                fuel_f = params[idx]
                idx += 1
            trans_f = None
            if "v.transmission = %s" in low:
                trans_f = params[idx]
                idx += 1
            max_rate_f = None
            if "v.daily_rate <= %s" in low:
                max_rate_f = params[idx]
                idx += 1
            search_f = None
            if "v.brand like %s" in low:
                raw_term = params[idx]
                search_f = raw_term.strip("%").replace("\\%", "%").replace("\\_", "_").replace("\\\\", "\\").lower()
                idx += 4
            date_range = None
            if "not exists" in low and "b.start_date <= %s and b.end_date >= %s" in low:
                req_end, req_start = params[idx], params[idx + 1]
                date_range = (req_start, req_end)
                idx += 2

            rows = []
            for v in self.state.vehicles:
                if "v.status = 'available'" in low and v["status"] != "available":
                    continue
                if status_f and v["status"] != status_f:
                    continue
                if vtype_f and v["vehicle_type"] != vtype_f:
                    continue
                if cat_f and v["category"].lower() != cat_f:
                    continue
                if fuel_f and v["fuel_type"] != fuel_f:
                    continue
                if trans_f and v["transmission"] != trans_f:
                    continue
                if max_rate_f is not None and float(v["daily_rate"]) > float(max_rate_f):
                    continue
                if search_f:
                    haystack = " ".join([v["brand"], v["model"], v["category"], v["registration_number"]]).lower()
                    if search_f not in haystack:
                        continue
                if date_range:
                    req_start, req_end = date_range
                    has_conflict = any(
                        b["vehicle_id"] == v["vehicle_id"]
                        and b["booking_status"] in ("pending", "confirmed", "active")
                        and b["start_date"] <= req_end
                        and b["end_date"] >= req_start
                        for b in self.state.bookings
                    )
                    if has_conflict:
                        continue
                revs = [r for r in self.state.reviews if r["vehicle_id"] == v["vehicle_id"]]
                row = dict(v)
                row["avg_rating"] = round(sum(r["rating"] for r in revs) / len(revs), 1) if revs else 0.0
                row["review_count"] = len(revs)
                rows.append(row)

            if "order by v.daily_rate asc" in low:
                rows.sort(key=lambda r: (r["daily_rate"], -r["vehicle_id"]))
            elif "order by v.daily_rate desc" in low:
                rows.sort(key=lambda r: (-r["daily_rate"], -r["vehicle_id"]))
            elif "order by avg_rating desc" in low:
                rows.sort(key=lambda r: (-r["avg_rating"], -r["review_count"]))
            elif "order by v.year desc" in low:
                rows.sort(key=lambda r: (-r["year"], -r["vehicle_id"]))
            else:
                rows.sort(key=lambda r: r["vehicle_id"])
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
        elif "select payment_id, payment_method, payment_status from payments where booking_id = %s" in low:
            self._results = [dict(p) for p in self.state.payments if p["booking_id"] == params[0]]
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
        elif "select booking_id, user_id, booking_status from bookings where booking_id = %s" in low or "select booking_id, user_id, vehicle_id, booking_status from bookings where booking_id = %s" in low or "select booking_id, user_id, vehicle_id, start_date, end_date, daily_rate_snapshot, booking_status from bookings where booking_id = %s" in low:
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
        elif "select payment_id, payment_status from payments where payment_id = %s" in low:
            self._results = [dict(p) for p in self.state.payments if p["payment_id"] == params[0]]
        elif low.startswith("update payments set payment_status = 'paid'") and "where payment_id = %s" in low:
            for p in self.state.payments:
                if p["payment_id"] == params[0]:
                    p["payment_status"] = "paid"
                    p["paid_at"] = p["paid_at"] or datetime.now()
        elif low.startswith("update payments set payment_status = %s where payment_id = %s"):
            for p in self.state.payments:
                if p["payment_id"] == params[1]:
                    p["payment_status"] = params[0]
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
    assert client.get("/api/auth/me").status_code == 401


def test_validators_and_late_fee_unit():
    from app.services.return_service import calculate_late_fee
    from app.validators import parse_bool, parse_int, validate_email, validate_password, validate_phone

    assert validate_email("  User@Example.COM ") == "user@example.com"
    with pytest.raises(ValidationError):
        validate_email("not-an-email")

    assert validate_phone("+91-9876543210") == "+91-9876543210"
    with pytest.raises(ValidationError):
        validate_phone("123")

    with pytest.raises(ValidationError):
        validate_password("short")

    # parse_bool handles string booleans safely (unlike Python bool("false"))
    assert parse_bool("false", default=True) is False
    assert parse_bool("0", default=True) is False
    assert parse_bool("true", default=False) is True
    assert parse_bool(None, default=True) is True
    with pytest.raises(ValidationError):
        parse_bool("maybe")

    # parse_int rejects booleans
    with pytest.raises(ValidationError):
        parse_int(True, "vehicle_id", min_val=1)

    # validate_vehicle_payload rejects protocol-relative // URLs
    with pytest.raises(ValidationError):
        validate_vehicle_payload(
            {
                "vehicle_type": "car",
                "brand": "Honda",
                "model": "City",
                "year": 2025,
                "registration_number": "KA-01-AA-1111",
                "category": "Sedan",
                "fuel_type": "petrol",
                "transmission": "automatic",
                "daily_rate": "60.00",
                "image_url": "//evil.example.com/x.png",
            }
        )

    # Max rental days (> 90) rejected
    d1 = date.today() + timedelta(days=1)
    d_long = d1 + timedelta(days=95)
    with pytest.raises(ValidationError):
        validate_rental_dates(d1.isoformat(), d_long.isoformat())

    # Late fee unit calculation (1.25x daily rate per overdue day)
    end_dt = date(2026, 12, 20)
    assert calculate_late_fee(end_dt, datetime(2026, 12, 20, 18, 0), Decimal("80.00")) == (0, Decimal("0.00"))
    assert calculate_late_fee(end_dt, datetime(2026, 12, 19, 12, 0), Decimal("80.00")) == (0, Decimal("0.00"))
    assert calculate_late_fee(end_dt, datetime(2026, 12, 23, 9, 30), Decimal("80.00")) == (3, Decimal("300.00"))


def test_security_config_headers_and_csrf(app_and_state):
    from config import Config

    # Production config rejects missing or placeholder SECRET_KEY
    with pytest.raises(RuntimeError):
        Config.validate_security({"TESTING": False, "SECRET_KEY": ""})
    with pytest.raises(RuntimeError):
        Config.validate_security({"TESTING": False, "SECRET_KEY": "change-this-to-a-strong-random-secret-key"})
    with pytest.raises(RuntimeError):
        Config.validate_security({"TESTING": False, "SECRET_KEY": "short"})
    Config.validate_security({"TESTING": False, "SECRET_KEY": "a-very-strong-random-32-byte-secret"})

    app_obj, _ = app_and_state
    client = app_obj.test_client()

    # Security headers present
    resp = client.get("/login")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"

    # Enforce CSRF protection on HTML form POSTs when CSRF_ENABLED is True
    app_obj.config["CSRF_ENABLED"] = True
    try:
        missing_csrf = client.post(
            "/login",
            data={"email": "aarav@example.com", "password": "Customer@123"},
        )
        assert missing_csrf.status_code == 403

        # Fetch login page to extract rendered csrf_token
        import re
        page_html = client.get("/login").data.decode("utf-8")
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', page_html)
        assert match is not None
        valid_csrf = client.post(
            "/login",
            data={
                "csrf_token": match.group(1),
                "email": "aarav@example.com",
                "password": "Customer@123",
            },
        )
        assert valid_csrf.status_code == 302
    finally:
        app_obj.config["CSRF_ENABLED"] = False


def test_catalog_filtering_sorting_and_date_availability(client, app_and_state):
    _, state = app_and_state
    state.vehicles.append(
        {
            "vehicle_id": 3,
            "vehicle_type": "bike",
            "brand": "Ather",
            "model": "450X Pro",
            "year": 2025,
            "registration_number": "KA-01-BK-2004",
            "category": "Electric Scooter",
            "fuel_type": "electric",
            "transmission": "automatic",
            "seating_capacity": 2,
            "daily_rate": Decimal("22.00"),
            "security_deposit": Decimal("80.00"),
            "status": "available",
            "image_url": "/static/images/bike-scooter.jpg",
            "description": "Electric scooter",
        }
    )

    # Filter by vehicle_type, fuel_type, max_rate, and search
    bikes = client.get("/api/vehicles?vehicle_type=bike&fuel_type=electric&max_rate=30").get_json()["vehicles"]
    assert len(bikes) == 1
    assert bikes[0]["brand"] == "Ather"

    # Sort price_asc puts Ather ($22) before Camry ($85)
    sorted_asc = client.get("/api/vehicles?sort=price_asc").get_json()["vehicles"]
    assert [v["vehicle_id"] for v in sorted_asc] == [3, 1]

    # Book Camry for d1..d2 and verify date-availability filter excludes Camry
    d1 = (date.today() + timedelta(days=5)).isoformat()
    d2 = (date.today() + timedelta(days=7)).isoformat()
    client.post("/login", json={"email": "aarav@example.com", "password": "Customer@123"})
    assert client.post(
        "/api/bookings",
        json={"vehicle_id": 1, "start_date": d1, "end_date": d2, "payment_method": "card"},
    ).status_code == 201

    avail_list = client.get(f"/api/vehicles?start_date={d1}&end_date={d2}").get_json()["vehicles"]
    assert [v["vehicle_id"] for v in avail_list] == [3]


def test_payment_verification_and_return_workflow_edge_cases(client, app_and_state):
    _, state = app_and_state
    d1 = (date.today() + timedelta(days=2)).isoformat()
    d2 = (date.today() + timedelta(days=3)).isoformat()
    too_early = (date.today() + timedelta(days=1)).isoformat() + "T10:00"

    # Customer books with card (paid)
    client.post("/login", json={"email": "aarav@example.com", "password": "Customer@123"})
    b1 = client.post(
        "/api/bookings",
        json={"vehicle_id": 1, "start_date": d1, "end_date": d2, "payment_method": "card"},
    ).get_json()["booking"]["booking_id"]

    # Admin marks payment failed -> booking cannot be approved
    client.post("/login", json={"email": "admin@velorent.com", "password": "Admin@123"})
    assert client.patch("/api/admin/payments/1", json={"payment_status": "failed"}).status_code == 200
    fail_app = client.post(f"/api/admin/bookings/{b1}/action", json={"action": "approve"})
    assert fail_app.status_code == 409

    # Restore payment to paid -> approve succeeds -> cannot activate if marked pending on online payment
    assert client.patch("/api/admin/payments/1", json={"payment_status": "paid"}).status_code == 200
    assert client.post(f"/api/admin/bookings/{b1}/action", json={"action": "approve"}).status_code == 200
    assert client.patch("/api/admin/payments/1", json={"payment_status": "pending"}).status_code == 200
    assert client.post(f"/api/admin/bookings/{b1}/action", json={"action": "activate"}).status_code == 409

    # Mark paid again -> activate succeeds
    assert client.patch("/api/admin/payments/1", json={"payment_status": "paid"}).status_code == 200
    assert client.post(f"/api/admin/bookings/{b1}/action", json={"action": "activate"}).status_code == 200

    # Return date earlier than start_date rejected with 400
    early_ret = client.post(
        f"/api/admin/returns/{b1}",
        json={"actual_return_date": too_early, "fuel_level": "full", "vehicle_condition": "good"},
    )
    assert early_ret.status_code == 400

    # Valid return succeeds, and duplicate return rejected with 409
    ok_ret = client.post(
        f"/api/admin/returns/{b1}",
        json={"actual_return_date": f"{d2}T15:00", "fuel_level": "full", "vehicle_condition": "good"},
    )
    assert ok_ret.status_code == 201
    dup_ret = client.post(
        f"/api/admin/returns/{b1}",
        json={"actual_return_date": f"{d2}T16:00", "fuel_level": "full", "vehicle_condition": "good"},
    )
    assert dup_ret.status_code == 409

    # Invalid status filters on admin endpoints return 400
    assert client.get("/api/admin/bookings?status=bogus").status_code == 400
    assert client.get("/api/admin/payments?status=bogus").status_code == 400
    assert client.get("/api/admin/vehicles?status=bogus").status_code == 400


def test_database_transaction_rollback_on_mid_flight_error(app_and_state, monkeypatch):
    app_obj, state = app_and_state
    client = app_obj.test_client()
    d1 = (date.today() + timedelta(days=2)).isoformat()
    d2 = (date.today() + timedelta(days=3)).isoformat()

    client.post("/login", json={"email": "aarav@example.com", "password": "Customer@123"})

    original_execute = FakeCursor.execute

    def failing_payment_insert(self, sql, params=()):
        if sql.strip().lower().startswith("insert into payments"):
            raise RuntimeError("Simulated payment insert failure")
        return original_execute(self, sql, params)

    monkeypatch.setattr(FakeCursor, "execute", failing_payment_insert)

    with pytest.raises(RuntimeError):
        client.post(
            "/api/bookings",
            json={"vehicle_id": 1, "start_date": d1, "end_date": d2, "payment_method": "card"},
        )

    # Transaction rollback must restore state so no orphaned booking exists
    assert len(state.bookings) == 0
    assert len(state.payments) == 0


def test_all_routes_templates_and_frontend_assets(app_and_state):
    from pathlib import Path
    import re

    app_obj, _ = app_and_state
    client = app_obj.test_client()

    # 1. Verify /health plus 404 and 405 handlers
    health = client.get("/health")
    assert health.status_code == 200
    assert health.get_json()["status"] == "ok"
    assert client.get("/non-existent-route").status_code == 404
    assert client.get("/api/non-existent").status_code == 404
    assert client.delete("/api/vehicles").status_code == 405

    # 2. Verify every url_for(...) in templates resolves to a registered Flask endpoint
    root_dir = Path(__file__).resolve().parent.parent
    registered_endpoints = {rule.endpoint for rule in app_obj.url_map.iter_rules()}
    url_for_re = re.compile(r"""url_for\(\s*['"]([^'"]+)['"]""")

    for tpl in (root_dir / "templates").rglob("*.html"):
        text = tpl.read_text(encoding="utf-8")
        for endpoint in url_for_re.findall(text):
            assert endpoint in registered_endpoints, f"Broken url_for('{endpoint}') in {tpl}"

    # 3. Verify every document.getElementById(...) in static/js/*.js exists in templates
    all_template_html = "\n".join(
        p.read_text(encoding="utf-8") for p in (root_dir / "templates").rglob("*.html")
    )
    get_id_re = re.compile(r"""getElementById\(\s*['"]([^'"]+)['"]\s*\)""")
    for js_file in (root_dir / "static" / "js").glob("*.js"):
        js_text = js_file.read_text(encoding="utf-8")
        for dom_id in get_id_re.findall(js_text):
            assert (
                f'id="{dom_id}"' in all_template_html or f"id='{dom_id}'" in all_template_html
            ), f"Missing DOM id '{dom_id}' referenced by {js_file.name}"

        # Basic delimiter balance check for JS files (ignoring strings/comments)
        assert js_text.count("{") == js_text.count("}"), f"Unbalanced braces in {js_file.name}"
        assert js_text.count("(") == js_text.count(")"), f"Unbalanced parentheses in {js_file.name}"


def test_customer_ownership_and_cancellation_guards(client, app_and_state):
    _, state = app_and_state
    d1 = (date.today() + timedelta(days=2)).isoformat()
    d2 = (date.today() + timedelta(days=3)).isoformat()

    # Register a second customer
    reg = client.post(
        "/register",
        json={
            "full_name": "Maya Nair",
            "email": "maya@example.com",
            "phone": "+91-9876501234",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    assert reg.status_code == 201

    # Aarav logs in and creates booking
    client.post("/login", json={"email": "aarav@example.com", "password": "Customer@123"})
    bid = client.post(
        "/api/bookings",
        json={"vehicle_id": 1, "start_date": d1, "end_date": d2, "payment_method": "card"},
    ).get_json()["booking"]["booking_id"]

    # Maya cannot view or cancel Aarav's booking
    client.post("/login", json={"email": "maya@example.com", "password": "Password123!"})
    assert client.get(f"/api/bookings/{bid}").status_code == 403
    assert client.post(f"/api/bookings/{bid}/cancel", json={"reason": "Unauthorized"}).status_code == 403

    # Admin activates booking -> Aarav cannot cancel an active booking
    client.post("/login", json={"email": "admin@velorent.com", "password": "Admin@123"})
    assert client.post(f"/api/admin/bookings/{bid}/action", json={"action": "approve"}).status_code == 200
    assert client.post(f"/api/admin/bookings/{bid}/action", json={"action": "activate"}).status_code == 200

    client.post("/login", json={"email": "aarav@example.com", "password": "Customer@123"})
    assert client.post(f"/api/bookings/{bid}/cancel", json={"reason": "Too late"}).status_code == 409



