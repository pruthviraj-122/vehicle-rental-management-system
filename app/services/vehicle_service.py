"""Vehicle catalog, search/filtering, availability checks, and admin CRUD."""

from decimal import Decimal
import math
import mysql.connector
from database import db_transaction, query_all, query_one
from app.services import ServiceError
from app.validators import VEHICLE_STATUSES, ValidationError, validate_enum, validate_rental_dates, validate_vehicle_payload


def list_vehicles(filters=None, include_unavailable=False):
    """Fetch vehicles with optional search, attribute filters, and date availability filtering."""
    filters = filters or {}
    conditions = []
    params = []

    if not include_unavailable:
        conditions.append("v.status = 'available'")
    elif filters.get("status"):
        status_val = validate_enum(filters["status"], VEHICLE_STATUSES, "vehicle status")
        conditions.append("v.status = %s")
        params.append(status_val)

    if filters.get("vehicle_type") in ("car", "bike"):
        conditions.append("v.vehicle_type = %s")
        params.append(filters["vehicle_type"])

    if filters.get("category"):
        conditions.append("LOWER(v.category) = %s")
        params.append(filters["category"].strip().lower())

    if filters.get("fuel_type") in ("petrol", "diesel", "electric", "hybrid"):
        conditions.append("v.fuel_type = %s")
        params.append(filters["fuel_type"])

    if filters.get("transmission") in ("manual", "automatic"):
        conditions.append("v.transmission = %s")
        params.append(filters["transmission"])

    if filters.get("max_rate"):
        try:
            max_rate = float(filters["max_rate"])
            if not math.isfinite(max_rate) or max_rate <= 0:
                raise ValidationError("Maximum daily rate must be a positive number.")
            conditions.append("v.daily_rate <= %s")
            params.append(max_rate)
        except ValueError as exc:
            raise ValidationError("Maximum daily rate must be a valid number.") from exc

    if filters.get("search"):
        cleaned_search = filters["search"].strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        term = f"%{cleaned_search}%"
        conditions.append(
            "(v.brand LIKE %s OR v.model LIKE %s OR v.category LIKE %s OR v.registration_number LIKE %s)"
        )
        params.extend([term, term, term, term])

    start_str = (filters.get("start_date") or "").strip()
    end_str = (filters.get("end_date") or "").strip()
    if (start_str and not end_str) or (end_str and not start_str):
        raise ValidationError("Both start_date and end_date are required when filtering by dates.")
    if start_str and end_str:
        start_date, end_date, _ = validate_rental_dates(start_str, end_str)
        conditions.append(
            """NOT EXISTS (
                SELECT 1 FROM bookings b
                WHERE b.vehicle_id = v.vehicle_id
                  AND b.booking_status IN ('pending', 'confirmed', 'active')
                  AND b.start_date <= %s
                  AND b.end_date >= %s
            )"""
        )
        params.extend([end_date, start_date])

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    sort_map = {
        "price_asc": "v.daily_rate ASC, v.vehicle_id DESC",
        "price_desc": "v.daily_rate DESC, v.vehicle_id DESC",
        "rating_desc": "avg_rating DESC, review_count DESC",
        "newest": "v.year DESC, v.vehicle_id DESC",
    }
    order_by = sort_map.get(filters.get("sort"), "v.vehicle_id ASC")

    sql = f"""
        SELECT
            v.*,
            COALESCE(ROUND(AVG(r.rating), 1), 0.0) AS avg_rating,
            COUNT(r.review_id) AS review_count
        FROM vehicles v
        LEFT JOIN reviews r ON r.vehicle_id = v.vehicle_id
        {where_clause}
        GROUP BY v.vehicle_id
        ORDER BY {order_by}
    """
    return query_all(sql, tuple(params))


def get_vehicle_by_id(vehicle_id):
    """Retrieve single vehicle details along with rating summary."""
    sql = """
        SELECT
            v.*,
            COALESCE(ROUND(AVG(r.rating), 1), 0.0) AS avg_rating,
            COUNT(r.review_id) AS review_count
        FROM vehicles v
        LEFT JOIN reviews r ON r.vehicle_id = v.vehicle_id
        WHERE v.vehicle_id = %s
        GROUP BY v.vehicle_id
    """
    return query_one(sql, (vehicle_id,))


def check_vehicle_availability(vehicle_id, start_str, end_str):
    """Validate dates and check whether a vehicle is available for booking."""
    start_date, end_date, total_days = validate_rental_dates(start_str, end_str)

    vehicle = query_one(
        "SELECT vehicle_id, brand, model, daily_rate, security_deposit, status FROM vehicles WHERE vehicle_id = %s",
        (vehicle_id,),
    )
    if not vehicle:
        raise ServiceError("Vehicle not found.", 404)

    daily_rate = Decimal(str(vehicle["daily_rate"])).quantize(Decimal("0.01"))
    total_amount = (daily_rate * total_days).quantize(Decimal("0.01"))
    security_deposit = Decimal(str(vehicle["security_deposit"])).quantize(Decimal("0.01"))

    if vehicle["status"] != "available":
        return {
            "available": False,
            "reason": f"Vehicle is currently {vehicle['status']} and cannot be booked.",
            "total_days": total_days,
            "daily_rate": float(daily_rate),
            "total_amount": float(total_amount),
            "security_deposit": float(security_deposit),
        }

    conflicts = query_all(
        """
        SELECT booking_id, start_date, end_date, booking_status
        FROM bookings
        WHERE vehicle_id = %s
          AND booking_status IN ('pending', 'confirmed', 'active')
          AND start_date <= %s
          AND end_date >= %s
        ORDER BY start_date ASC
        """,
        (vehicle_id, end_date, start_date),
    )

    if conflicts:
        return {
            "available": False,
            "reason": "Vehicle already has an overlapping booking during the selected dates.",
            "total_days": total_days,
            "daily_rate": float(daily_rate),
            "total_amount": float(total_amount),
            "security_deposit": float(security_deposit),
            "conflicts": [
                {
                    "start_date": c["start_date"].isoformat() if hasattr(c["start_date"], "isoformat") else str(c["start_date"]),
                    "end_date": c["end_date"].isoformat() if hasattr(c["end_date"], "isoformat") else str(c["end_date"]),
                }
                for c in conflicts
            ],
        }

    return {
        "available": True,
        "reason": "Vehicle is available for your selected dates.",
        "total_days": total_days,
        "daily_rate": float(daily_rate),
        "total_amount": float(total_amount),
        "security_deposit": float(security_deposit),
    }


def create_vehicle(payload):
    """Create a new vehicle record."""
    data = validate_vehicle_payload(payload)
    try:
        with db_transaction() as (_, cursor):
            cursor.execute(
                """
                INSERT INTO vehicles (
                    vehicle_type, brand, model, year, registration_number, category,
                    fuel_type, transmission, seating_capacity, daily_rate,
                    security_deposit, status, image_url, description
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    data["vehicle_type"],
                    data["brand"],
                    data["model"],
                    data["year"],
                    data["registration_number"],
                    data["category"],
                    data["fuel_type"],
                    data["transmission"],
                    data["seating_capacity"],
                    data["daily_rate"],
                    data["security_deposit"],
                    data["status"],
                    data["image_url"],
                    data["description"],
                ),
            )
            vehicle_id = cursor.lastrowid
        return get_vehicle_by_id(vehicle_id)
    except mysql.connector.IntegrityError as exc:
        raise ServiceError("A vehicle with this registration number already exists.", 409) from exc


def update_vehicle(vehicle_id, payload):
    """Update an existing vehicle record."""
    existing = get_vehicle_by_id(vehicle_id)
    if not existing:
        raise ServiceError("Vehicle not found.", 404)

    data = validate_vehicle_payload(payload)
    try:
        with db_transaction() as (_, cursor):
            cursor.execute(
                """
                UPDATE vehicles
                SET vehicle_type = %s,
                    brand = %s,
                    model = %s,
                    year = %s,
                    registration_number = %s,
                    category = %s,
                    fuel_type = %s,
                    transmission = %s,
                    seating_capacity = %s,
                    daily_rate = %s,
                    security_deposit = %s,
                    status = %s,
                    image_url = %s,
                    description = %s
                WHERE vehicle_id = %s
                """,
                (
                    data["vehicle_type"],
                    data["brand"],
                    data["model"],
                    data["year"],
                    data["registration_number"],
                    data["category"],
                    data["fuel_type"],
                    data["transmission"],
                    data["seating_capacity"],
                    data["daily_rate"],
                    data["security_deposit"],
                    data["status"],
                    data["image_url"],
                    data["description"],
                    vehicle_id,
                ),
            )
        return get_vehicle_by_id(vehicle_id)
    except mysql.connector.IntegrityError as exc:
        raise ServiceError("A vehicle with this registration number already exists.", 409) from exc


def delete_vehicle(vehicle_id):
    """Delete a vehicle if it has no associated bookings."""
    existing = get_vehicle_by_id(vehicle_id)
    if not existing:
        raise ServiceError("Vehicle not found.", 404)

    try:
        with db_transaction() as (_, cursor):
            cursor.execute("SELECT COUNT(*) AS cnt FROM bookings WHERE vehicle_id = %s", (vehicle_id,))
            row = cursor.fetchone()
            if row and row["cnt"] > 0:
                raise ServiceError(
                    "Cannot delete a vehicle with existing bookings. Set its status to 'inactive' instead.",
                    409,
                )
            cursor.execute("DELETE FROM vehicles WHERE vehicle_id = %s", (vehicle_id,))
    except mysql.connector.IntegrityError as exc:
        raise ServiceError(
            "Cannot delete a vehicle referenced by existing records. Set its status to 'inactive' instead.",
            409,
        ) from exc


def update_vehicle_status(vehicle_id, new_status):
    """Update only a vehicle's operational status (available, maintenance, inactive)."""
    status = validate_enum(new_status, VEHICLE_STATUSES, "vehicle status")
    with db_transaction() as (_, cursor):
        cursor.execute("SELECT vehicle_id FROM vehicles WHERE vehicle_id = %s FOR UPDATE", (vehicle_id,))
        if not cursor.fetchone():
            raise ServiceError("Vehicle not found.", 404)
        cursor.execute("UPDATE vehicles SET status = %s WHERE vehicle_id = %s", (status, vehicle_id))
    return {"vehicle_id": vehicle_id, "status": status}


def list_vehicle_categories():
    """Aggregate car and bike counts by vehicle_type and category."""
    sql = """
        SELECT
            vehicle_type,
            category,
            COUNT(*) AS vehicle_count,
            SUM(CASE WHEN status = 'available' THEN 1 ELSE 0 END) AS available_count
        FROM vehicles
        GROUP BY vehicle_type, category
        ORDER BY vehicle_type ASC, vehicle_count DESC, category ASC
    """
    return query_all(sql)
