"""Vehicle return inspection, automatic late fee calculation, and booking completion service."""

import uuid
from datetime import datetime
from decimal import Decimal
from database import db_transaction, query_all, query_one
from app.services import ServiceError
from app.validators import (
    FUEL_LEVELS,
    PAYMENT_METHODS,
    VEHICLE_CONDITIONS,
    ValidationError,
    parse_bool,
    parse_datetime,
    parse_decimal,
    parse_int,
    validate_enum,
)

LATE_FEE_MULTIPLIER = Decimal("1.25")


def calculate_late_fee(end_date, actual_return_dt, daily_rate):
    """Calculate overdue days and applicable late fee (1.25x daily rate per late day)."""
    return_date_only = actual_return_dt.date() if isinstance(actual_return_dt, datetime) else actual_return_dt
    late_days = max(0, (return_date_only - end_date).days)
    rate = Decimal(str(daily_rate)).quantize(Decimal("0.01"))
    fee = (Decimal(late_days) * rate * LATE_FEE_MULTIPLIER).quantize(Decimal("0.01"))
    return late_days, fee


def preview_return(booking_id, actual_return_str=None):
    """Preview expected vs actual return dates and calculated late fee for a booking."""
    booking = query_one(
        """
        SELECT b.booking_id, b.start_date, b.end_date, b.daily_rate_snapshot, b.booking_status,
               v.brand, v.model, u.full_name AS customer_name
        FROM bookings b
        JOIN vehicles v ON v.vehicle_id = b.vehicle_id
        JOIN users u ON u.user_id = b.user_id
        WHERE b.booking_id = %s
        """,
        (booking_id,),
    )
    if not booking:
        raise ServiceError("Booking not found.", 404)

    actual_dt = parse_datetime(actual_return_str, "Actual return date") if actual_return_str else datetime.now()
    late_days, suggested_late_fee = calculate_late_fee(
        booking["end_date"], actual_dt, booking["daily_rate_snapshot"]
    )
    return {
        "booking_id": booking_id,
        "end_date": booking["end_date"].isoformat(),
        "actual_return_date": actual_dt.strftime("%Y-%m-%d %H:%M"),
        "daily_rate_snapshot": float(booking["daily_rate_snapshot"]),
        "late_days": late_days,
        "late_fee_multiplier": float(LATE_FEE_MULTIPLIER),
        "suggested_late_fee": float(suggested_late_fee),
    }


def process_return(booking_id, admin_user_id, payload):
    """Record a vehicle return, finalize fees, and mark the booking completed atomically."""
    actual_return_date = parse_datetime(payload.get("actual_return_date"), "Actual return date")
    odometer_reading = parse_int(
        payload.get("odometer_reading"), "Odometer reading", min_val=0, max_val=2000000, required=False
    )
    fuel_level = validate_enum(payload.get("fuel_level", "full"), FUEL_LEVELS, "fuel level")
    vehicle_condition = validate_enum(
        payload.get("vehicle_condition", "good"), VEHICLE_CONDITIONS, "vehicle condition"
    )
    raw_late_fee = payload.get("late_fee")
    damage_fee = parse_decimal(payload.get("damage_fee", "0.00"), "Damage fee", min_val=Decimal("0.00"))
    remarks = (payload.get("remarks") or "").strip()[:1000] or None
    mark_pending_paid = parse_bool(payload.get("mark_pending_paid"), default=True)
    send_to_maintenance = parse_bool(payload.get("send_to_maintenance"), default=False) or vehicle_condition == "major_damage"
    fee_payment_method = validate_enum(
        payload.get("fee_payment_method", "cash"), PAYMENT_METHODS, "fee payment method"
    )
    fee_collected = parse_bool(payload.get("fee_collected"), default=True)

    with db_transaction() as (_, cursor):
        cursor.execute(
            """
            SELECT booking_id, user_id, vehicle_id, start_date, end_date, daily_rate_snapshot, booking_status
            FROM bookings
            WHERE booking_id = %s
            FOR UPDATE
            """,
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking:
            raise ServiceError("Booking not found.", 404)
        if booking["booking_status"] not in ("confirmed", "active"):
            raise ServiceError(
                f"Cannot process return for a booking with status '{booking['booking_status']}'.",
                409,
            )
        if actual_return_date.date() < booking["start_date"]:
            raise ValidationError("Actual return date cannot be earlier than the booking start date.")

        cursor.execute("SELECT return_id FROM `returns` WHERE booking_id = %s", (booking_id,))
        if cursor.fetchone():
            raise ServiceError("A return record already exists for this booking.", 409)

        late_days, auto_late_fee = calculate_late_fee(
            booking["end_date"], actual_return_date, booking["daily_rate_snapshot"]
        )
        if raw_late_fee is None or str(raw_late_fee).strip() == "" or str(raw_late_fee).strip().lower() == "auto":
            late_fee = auto_late_fee
        else:
            late_fee = parse_decimal(raw_late_fee, "Late fee", min_val=Decimal("0.00"))

        cursor.execute(
            """
            INSERT INTO `returns` (
                booking_id, processed_by, actual_return_date, odometer_reading,
                fuel_level, vehicle_condition, late_fee, damage_fee, remarks
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                booking_id,
                admin_user_id,
                actual_return_date,
                odometer_reading,
                fuel_level,
                vehicle_condition,
                late_fee,
                damage_fee,
                remarks,
            ),
        )
        return_id = cursor.lastrowid

        cursor.execute(
            "UPDATE bookings SET booking_status = 'completed' WHERE booking_id = %s",
            (booking_id,),
        )

        if mark_pending_paid:
            cursor.execute(
                """
                UPDATE payments
                SET payment_status = 'paid', paid_at = COALESCE(paid_at, NOW())
                WHERE booking_id = %s AND payment_status = 'pending'
                """,
                (booking_id,),
            )

        extra_fees = (late_fee + damage_fee).quantize(Decimal("0.01"))
        if extra_fees > Decimal("0.00"):
            fee_status = "paid" if fee_collected else "pending"
            fee_paid_at = datetime.now() if fee_collected else None
            tx_ref = f"FEE-{uuid.uuid4().hex[:12].upper()}"
            cursor.execute(
                """
                INSERT INTO payments (
                    booking_id, user_id, amount, payment_method, payment_status, transaction_ref, paid_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (booking_id, booking["user_id"], extra_fees, fee_payment_method, fee_status, tx_ref, fee_paid_at),
            )

        if send_to_maintenance:
            cursor.execute(
                "UPDATE vehicles SET status = 'maintenance' WHERE vehicle_id = %s",
                (booking["vehicle_id"],),
            )

    return {
        "return_id": return_id,
        "booking_id": booking_id,
        "booking_status": "completed",
        "late_days": late_days,
        "late_fee": float(late_fee),
        "damage_fee": float(damage_fee),
        "extra_fees": float(extra_fees),
    }


def list_all_returns():
    """List all processed vehicle returns with booking, vehicle, and admin details."""
    sql = """
        SELECT
            ret.*,
            b.user_id,
            b.vehicle_id,
            b.start_date,
            b.end_date,
            b.total_amount,
            u.full_name AS customer_name,
            adm.full_name AS processed_by_name,
            v.brand,
            v.model,
            v.registration_number
        FROM `returns` ret
        JOIN bookings b ON b.booking_id = ret.booking_id
        JOIN users u ON u.user_id = b.user_id
        JOIN users adm ON adm.user_id = ret.processed_by
        JOIN vehicles v ON v.vehicle_id = b.vehicle_id
        ORDER BY ret.actual_return_date DESC, ret.return_id DESC
    """
    return query_all(sql)
