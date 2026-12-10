"""Payment queries and administrative payment management."""

from database import db_transaction, query_all
from app.services import ServiceError
from app.validators import PAYMENT_STATUSES, validate_enum


def list_user_payments(user_id):
    """Fetch all payment records belonging to a customer."""
    sql = """
        SELECT
            p.*,
            b.start_date,
            b.end_date,
            b.booking_status,
            v.brand,
            v.model,
            v.vehicle_type,
            v.registration_number
        FROM payments p
        JOIN bookings b ON b.booking_id = p.booking_id
        JOIN vehicles v ON v.vehicle_id = b.vehicle_id
        WHERE p.user_id = %s
        ORDER BY p.created_at DESC, p.payment_id DESC
    """
    return query_all(sql, (user_id,))


def list_all_payments(status_filter=None):
    """Fetch all payments for the admin panel."""
    conditions = []
    params = []
    if status_filter:
        status_val = validate_enum(status_filter, PAYMENT_STATUSES, "payment status")
        conditions.append("p.payment_status = %s")
        params.append(status_val)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    sql = f"""
        SELECT
            p.*,
            u.full_name AS customer_name,
            u.email AS customer_email,
            b.start_date,
            b.end_date,
            b.booking_status,
            v.brand,
            v.model,
            v.registration_number
        FROM payments p
        JOIN users u ON u.user_id = p.user_id
        JOIN bookings b ON b.booking_id = p.booking_id
        JOIN vehicles v ON v.vehicle_id = b.vehicle_id
        {where_clause}
        ORDER BY p.created_at DESC, p.payment_id DESC
    """
    return query_all(sql, tuple(params))


def update_payment_status(payment_id, new_status):
    """Update a payment status (admin action)."""
    status = validate_enum(new_status, PAYMENT_STATUSES, "payment status")
    with db_transaction() as (_, cursor):
        cursor.execute(
            "SELECT payment_id, payment_status FROM payments WHERE payment_id = %s FOR UPDATE",
            (payment_id,),
        )
        payment = cursor.fetchone()
        if not payment:
            raise ServiceError("Payment record not found.", 404)

        if status == "paid":
            cursor.execute(
                "UPDATE payments SET payment_status = 'paid', paid_at = COALESCE(paid_at, NOW()) WHERE payment_id = %s",
                (payment_id,),
            )
        else:
            cursor.execute(
                "UPDATE payments SET payment_status = %s WHERE payment_id = %s",
                (status, payment_id),
            )
    return {"payment_id": payment_id, "payment_status": status}
