"""Transactional booking creation, cancellation, and admin approval workflows."""

import uuid
from datetime import datetime
from decimal import Decimal
from database import db_transaction, query_all, query_one
from app.services import ServiceError
from app.validators import (
    BOOKING_STATUSES,
    PAYMENT_METHODS,
    require_non_empty,
    validate_enum,
    validate_rental_dates,
)


def _settle_cancelled_or_rejected_payments(cursor, booking_id):
    """Refund paid payments and mark pending payments failed when a booking is cancelled/rejected."""
    cursor.execute(
        """
        UPDATE payments
        SET payment_status = CASE
            WHEN payment_status = 'paid' THEN 'refunded'
            WHEN payment_status = 'pending' THEN 'failed'
            ELSE payment_status
        END
        WHERE booking_id = %s
        """,
        (booking_id,),
    )


def _verify_payment_for_transition(cursor, booking_id, action):
    """Verify payment status before approving or activating a booking."""
    cursor.execute(
        """
        SELECT payment_id, payment_method, payment_status
        FROM payments
        WHERE booking_id = %s
        ORDER BY payment_id ASC
        LIMIT 1
        """,
        (booking_id,),
    )
    payment = cursor.fetchone()
    if not payment:
        return
    if payment["payment_status"] in ("failed", "refunded"):
        raise ServiceError(
            f"Cannot {action} booking because payment status is '{payment['payment_status']}'.",
            409,
        )
    if action == "activate" and payment["payment_method"] != "cash" and payment["payment_status"] != "paid":
        raise ServiceError(
            "Online payment must be 'paid' before marking the vehicle picked up.",
            409,
        )


def create_booking(user_id, vehicle_id, start_str, end_str, payment_method, pickup_location=None, notes=None):
    """Create a booking and initial payment record inside a single atomic transaction."""
    start_date, end_date, total_days = validate_rental_dates(start_str, end_str)
    method = validate_enum(payment_method or "card", PAYMENT_METHODS, "payment method")
    location = (pickup_location or "").strip() or "Main Hub - Downtown"
    if len(location) > 150:
        raise ServiceError("Pickup location must be at most 150 characters.", 400)
    cleaned_notes = (notes or "").strip()[:500] or None

    with db_transaction() as (_, cursor):
        cursor.execute(
            """
            SELECT vehicle_id, brand, model, daily_rate, status
            FROM vehicles
            WHERE vehicle_id = %s
            FOR UPDATE
            """,
            (vehicle_id,),
        )
        vehicle = cursor.fetchone()
        if not vehicle:
            raise ServiceError("Selected vehicle does not exist.", 404)
        if vehicle["status"] != "available":
            raise ServiceError(
                f"Vehicle is currently {vehicle['status']} and unavailable for booking.",
                409,
            )

        cursor.execute(
            """
            SELECT booking_id
            FROM bookings
            WHERE vehicle_id = %s
              AND booking_status IN ('pending', 'confirmed', 'active')
              AND start_date <= %s
              AND end_date >= %s
            FOR UPDATE
            """,
            (vehicle_id, end_date, start_date),
        )
        if cursor.fetchone():
            raise ServiceError(
                "This vehicle is already booked for all or part of your selected dates.",
                409,
            )

        daily_rate = Decimal(str(vehicle["daily_rate"])).quantize(Decimal("0.01"))
        total_amount = (daily_rate * total_days).quantize(Decimal("0.01"))

        cursor.execute(
            """
            INSERT INTO bookings (
                user_id, vehicle_id, start_date, end_date, total_days,
                daily_rate_snapshot, total_amount, booking_status,
                pickup_location, notes
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending', %s, %s)
            """,
            (
                user_id,
                vehicle_id,
                start_date,
                end_date,
                total_days,
                daily_rate,
                total_amount,
                location,
                cleaned_notes,
            ),
        )
        booking_id = cursor.lastrowid

        tx_ref = f"TXN-{uuid.uuid4().hex[:12].upper()}"
        payment_status = "pending" if method == "cash" else "paid"
        paid_at = None if method == "cash" else datetime.now()

        cursor.execute(
            """
            INSERT INTO payments (
                booking_id, user_id, amount, payment_method, payment_status, transaction_ref, paid_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (booking_id, user_id, total_amount, method, payment_status, tx_ref, paid_at),
        )

    return {
        "booking_id": booking_id,
        "vehicle_id": vehicle_id,
        "vehicle_name": f"{vehicle['brand']} {vehicle['model']}",
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "total_days": total_days,
        "daily_rate": float(daily_rate),
        "total_amount": float(total_amount),
        "booking_status": "pending",
        "payment_method": method,
        "payment_status": payment_status,
        "transaction_ref": tx_ref,
    }


def list_user_bookings(user_id):
    """Fetch complete booking history for a customer with vehicle, payment, return, and review status."""
    sql = """
        SELECT
            b.*,
            v.vehicle_type,
            v.brand,
            v.model,
            v.registration_number,
            v.image_url,
            v.category,
            (
                SELECT p.payment_status
                FROM payments p
                WHERE p.booking_id = b.booking_id
                ORDER BY p.payment_id ASC
                LIMIT 1
            ) AS payment_status,
            (
                SELECT p.payment_method
                FROM payments p
                WHERE p.booking_id = b.booking_id
                ORDER BY p.payment_id ASC
                LIMIT 1
            ) AS payment_method,
            (
                SELECT COALESCE(SUM(CASE WHEN p2.payment_status = 'paid' THEN p2.amount ELSE 0 END), 0)
                FROM payments p2
                WHERE p2.booking_id = b.booking_id
            ) AS total_paid,
            ret.return_id,
            ret.actual_return_date,
            ret.vehicle_condition,
            ret.late_fee,
            ret.damage_fee,
            rev.review_id,
            rev.rating AS review_rating,
            rev.comment AS review_comment
        FROM bookings b
        JOIN vehicles v ON v.vehicle_id = b.vehicle_id
        LEFT JOIN `returns` ret ON ret.booking_id = b.booking_id
        LEFT JOIN reviews rev ON rev.booking_id = b.booking_id
        WHERE b.user_id = %s
        ORDER BY b.created_at DESC, b.booking_id DESC
    """
    return query_all(sql, (user_id,))


def get_booking_by_id(booking_id, actor_user_id, actor_role):
    """Fetch a single booking with vehicle/payment details, enforcing ownership or admin access."""
    sql = """
        SELECT
            b.*,
            v.vehicle_type,
            v.brand,
            v.model,
            v.registration_number,
            v.category
        FROM bookings b
        JOIN vehicles v ON v.vehicle_id = b.vehicle_id
        WHERE b.booking_id = %s
    """
    booking = query_one(sql, (booking_id,))
    if not booking:
        raise ServiceError("Booking not found.", 404)
    if actor_role != "admin" and booking["user_id"] != actor_user_id:
        raise ServiceError("You are not authorized to view this booking.", 403)
    return booking


def get_admin_booking_details(booking_id):
    """Fetch complete booking details for admin inspection, including customer, payments, and return."""
    booking = query_one(
        """
        SELECT
            b.*,
            u.full_name AS customer_name,
            u.email AS customer_email,
            u.phone AS customer_phone,
            u.driver_license_no,
            v.vehicle_type,
            v.brand,
            v.model,
            v.year,
            v.category,
            v.registration_number,
            v.status AS vehicle_status,
            v.security_deposit
        FROM bookings b
        JOIN users u ON u.user_id = b.user_id
        JOIN vehicles v ON v.vehicle_id = b.vehicle_id
        WHERE b.booking_id = %s
        """,
        (booking_id,),
    )
    if not booking:
        raise ServiceError("Booking not found.", 404)

    payments = query_all(
        """
        SELECT payment_id, amount, payment_method, payment_status, transaction_ref, paid_at, created_at
        FROM payments
        WHERE booking_id = %s
        ORDER BY payment_id ASC
        """,
        (booking_id,),
    )

    return_record = query_one(
        """
        SELECT ret.*, adm.full_name AS processed_by_name
        FROM `returns` ret
        JOIN users adm ON adm.user_id = ret.processed_by
        WHERE ret.booking_id = %s
        """,
        (booking_id,),
    )

    return {
        "booking": booking,
        "payments": payments,
        "return_record": return_record,
    }


def list_all_bookings(status_filter=None):
    """Fetch all bookings for admin review and management."""
    conditions = []
    params = []
    if status_filter:
        status_val = validate_enum(status_filter, BOOKING_STATUSES, "booking status")
        conditions.append("b.booking_status = %s")
        params.append(status_val)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    sql = f"""
        SELECT
            b.*,
            u.full_name AS customer_name,
            u.email AS customer_email,
            u.phone AS customer_phone,
            v.vehicle_type,
            v.brand,
            v.model,
            v.registration_number,
            v.status AS vehicle_status,
            (
                SELECT p.payment_status
                FROM payments p
                WHERE p.booking_id = b.booking_id
                ORDER BY p.payment_id ASC
                LIMIT 1
            ) AS payment_status,
            (
                SELECT p.payment_method
                FROM payments p
                WHERE p.booking_id = b.booking_id
                ORDER BY p.payment_id ASC
                LIMIT 1
            ) AS payment_method,
            ret.return_id,
            ret.actual_return_date,
            ret.late_fee,
            ret.damage_fee
        FROM bookings b
        JOIN users u ON u.user_id = b.user_id
        JOIN vehicles v ON v.vehicle_id = b.vehicle_id
        LEFT JOIN `returns` ret ON ret.booking_id = b.booking_id
        {where_clause}
        ORDER BY b.created_at DESC, b.booking_id DESC
    """
    return query_all(sql, tuple(params))


def cancel_booking(booking_id, actor_user_id, actor_role, reason=None):
    """Cancel an eligible booking and update associated payment statuses atomically."""
    cleaned_reason = (reason or "").strip()[:255] or "Cancelled by user"

    with db_transaction() as (_, cursor):
        cursor.execute(
            """
            SELECT booking_id, user_id, booking_status
            FROM bookings
            WHERE booking_id = %s
            FOR UPDATE
            """,
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking:
            raise ServiceError("Booking not found.", 404)

        if actor_role != "admin" and booking["user_id"] != actor_user_id:
            raise ServiceError("You are not authorized to cancel this booking.", 403)

        if booking["booking_status"] not in ("pending", "confirmed"):
            raise ServiceError(
                f"Bookings with status '{booking['booking_status']}' cannot be cancelled.",
                409,
            )

        cursor.execute(
            """
            UPDATE bookings
            SET booking_status = 'cancelled',
                cancelled_at = NOW(),
                cancellation_reason = %s
            WHERE booking_id = %s
            """,
            (cleaned_reason, booking_id),
        )

        _settle_cancelled_or_rejected_payments(cursor, booking_id)

    return {"booking_id": booking_id, "booking_status": "cancelled"}


def update_booking_status(booking_id, action, reason=None):
    """Admin transition for booking lifecycle: approve, reject, or activate."""
    normalized = require_non_empty(action, "Action", 20).lower()
    if normalized not in ("approve", "reject", "activate"):
        raise ServiceError("Invalid booking action. Use approve, reject, or activate.", 400)

    with db_transaction() as (_, cursor):
        cursor.execute(
            """
            SELECT b.booking_id, b.vehicle_id, b.start_date, b.end_date, b.booking_status,
                   v.status AS vehicle_status
            FROM bookings b
            JOIN vehicles v ON v.vehicle_id = b.vehicle_id
            WHERE b.booking_id = %s
            FOR UPDATE
            """,
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking:
            raise ServiceError("Booking not found.", 404)

        if normalized == "approve":
            if booking["booking_status"] != "pending":
                raise ServiceError("Only pending bookings can be approved.", 409)
            if booking["vehicle_status"] != "available":
                raise ServiceError(
                    f"Cannot approve booking because vehicle status is '{booking['vehicle_status']}'.",
                    409,
                )
            _verify_payment_for_transition(cursor, booking_id, "approve")
            cursor.execute(
                """
                SELECT booking_id
                FROM bookings
                WHERE vehicle_id = %s
                  AND booking_id <> %s
                  AND booking_status IN ('confirmed', 'active')
                  AND start_date <= %s
                  AND end_date >= %s
                FOR UPDATE
                """,
                (booking["vehicle_id"], booking_id, booking["end_date"], booking["start_date"]),
            )
            if cursor.fetchone():
                raise ServiceError(
                    "Cannot approve: another confirmed or active booking overlaps these dates.",
                    409,
                )
            new_status = "confirmed"
            cursor.execute(
                "UPDATE bookings SET booking_status = 'confirmed' WHERE booking_id = %s",
                (booking_id,),
            )

        elif normalized == "reject":
            if booking["booking_status"] != "pending":
                raise ServiceError("Only pending bookings can be rejected.", 409)
            new_status = "rejected"
            rej_reason = (reason or "").strip()[:255] or "Rejected by administrator"
            cursor.execute(
                """
                UPDATE bookings
                SET booking_status = 'rejected',
                    cancelled_at = NOW(),
                    cancellation_reason = %s
                WHERE booking_id = %s
                """,
                (rej_reason, booking_id),
            )
            _settle_cancelled_or_rejected_payments(cursor, booking_id)

        else:  # activate
            if booking["booking_status"] != "confirmed":
                raise ServiceError("Only confirmed bookings can be marked active (picked up).", 409)
            _verify_payment_for_transition(cursor, booking_id, "activate")
            new_status = "active"
            cursor.execute(
                "UPDATE bookings SET booking_status = 'active' WHERE booking_id = %s",
                (booking_id,),
            )

    return {"booking_id": booking_id, "booking_status": new_status}
