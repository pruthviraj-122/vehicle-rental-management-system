"""Administrative analytics, statistics, and customer management."""

from database import db_transaction, query_all, query_one
from app.services import ServiceError
from app.validators import validate_enum


def get_dashboard_stats():
    """Aggregate KPIs, revenue, booking status breakdown, and top vehicles for the admin dashboard."""
    vehicle_stats = query_one(
        """
        SELECT
            COUNT(*) AS total_vehicles,
            SUM(CASE WHEN vehicle_type = 'car' THEN 1 ELSE 0 END) AS total_cars,
            SUM(CASE WHEN vehicle_type = 'bike' THEN 1 ELSE 0 END) AS total_bikes,
            SUM(CASE WHEN status = 'available' THEN 1 ELSE 0 END) AS available_vehicles,
            SUM(CASE WHEN status = 'maintenance' THEN 1 ELSE 0 END) AS maintenance_vehicles
        FROM vehicles
        """
    ) or {}

    customer_stats = query_one(
        """
        SELECT
            COUNT(*) AS total_customers,
            SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active_customers
        FROM users
        WHERE role = 'customer'
        """
    ) or {}

    booking_stats = query_one(
        """
        SELECT
            COUNT(*) AS total_bookings,
            SUM(CASE WHEN booking_status = 'pending' THEN 1 ELSE 0 END) AS pending_bookings,
            SUM(CASE WHEN booking_status = 'confirmed' THEN 1 ELSE 0 END) AS confirmed_bookings,
            SUM(CASE WHEN booking_status = 'active' THEN 1 ELSE 0 END) AS active_bookings,
            SUM(CASE WHEN booking_status = 'completed' THEN 1 ELSE 0 END) AS completed_bookings,
            SUM(CASE WHEN booking_status = 'cancelled' THEN 1 ELSE 0 END) AS cancelled_bookings,
            SUM(CASE WHEN booking_status = 'rejected' THEN 1 ELSE 0 END) AS rejected_bookings
        FROM bookings
        """
    ) or {}

    revenue_stats = query_one(
        """
        SELECT
            COALESCE(SUM(CASE WHEN payment_status = 'paid' THEN amount ELSE 0 END), 0.00) AS total_revenue,
            COALESCE(SUM(CASE WHEN payment_status = 'pending' THEN amount ELSE 0 END), 0.00) AS pending_revenue,
            COALESCE(SUM(CASE WHEN payment_status = 'refunded' THEN amount ELSE 0 END), 0.00) AS refunded_amount
        FROM payments
        """
    ) or {}

    top_vehicles = query_all(
        """
        SELECT
            v.vehicle_id,
            v.brand,
            v.model,
            v.vehicle_type,
            COUNT(b.booking_id) AS booking_count,
            COALESCE(SUM(CASE WHEN b.booking_status IN ('confirmed', 'active', 'completed') THEN b.total_amount ELSE 0 END), 0.00) AS booked_value
        FROM vehicles v
        LEFT JOIN bookings b ON b.vehicle_id = v.vehicle_id
        GROUP BY v.vehicle_id, v.brand, v.model, v.vehicle_type
        ORDER BY booking_count DESC, booked_value DESC
        LIMIT 5
        """
    )

    return {
        "vehicles": vehicle_stats,
        "customers": customer_stats,
        "bookings": booking_stats,
        "revenue": revenue_stats,
        "top_vehicles": top_vehicles,
    }


def list_customers():
    """List all customer accounts along with rental counts and total paid spend."""
    sql = """
        SELECT
            u.user_id,
            u.full_name,
            u.email,
            u.phone,
            u.driver_license_no,
            u.status,
            u.created_at,
            COUNT(DISTINCT b.booking_id) AS total_bookings,
            COALESCE(SUM(CASE WHEN p.payment_status = 'paid' THEN p.amount ELSE 0 END), 0.00) AS total_spent
        FROM users u
        LEFT JOIN bookings b ON b.user_id = u.user_id
        LEFT JOIN payments p ON p.booking_id = b.booking_id
        WHERE u.role = 'customer'
        GROUP BY u.user_id
        ORDER BY u.created_at DESC
    """
    return query_all(sql)


def update_customer_status(user_id, new_status):
    """Activate or deactivate a customer account."""
    status = validate_enum(new_status, {"active", "inactive"}, "customer status")
    with db_transaction() as (_, cursor):
        cursor.execute(
            "SELECT user_id, role FROM users WHERE user_id = %s FOR UPDATE",
            (user_id,),
        )
        user = cursor.fetchone()
        if not user:
            raise ServiceError("Customer not found.", 404)
        if user["role"] != "customer":
            raise ServiceError("Cannot modify status of an administrator account here.", 403)
        cursor.execute("UPDATE users SET status = %s WHERE user_id = %s", (status, user_id))
    return {"user_id": user_id, "status": status}


def get_customer_bookings(user_id):
    """Fetch customer profile and their complete booking history for admin review."""
    customer = query_one(
        """
        SELECT user_id, full_name, email, phone, driver_license_no, status, created_at
        FROM users
        WHERE user_id = %s AND role = 'customer'
        """,
        (user_id,),
    )
    if not customer:
        raise ServiceError("Customer not found.", 404)

    bookings = query_all(
        """
        SELECT
            b.*,
            v.vehicle_type,
            v.brand,
            v.model,
            v.registration_number,
            (
                SELECT p.payment_status
                FROM payments p
                WHERE p.booking_id = b.booking_id
                ORDER BY p.payment_id ASC
                LIMIT 1
            ) AS payment_status
        FROM bookings b
        JOIN vehicles v ON v.vehicle_id = b.vehicle_id
        WHERE b.user_id = %s
        ORDER BY b.created_at DESC, b.booking_id DESC
        """,
        (user_id,),
    )
    return {"customer": customer, "bookings": bookings}
