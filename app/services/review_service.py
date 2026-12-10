"""Customer review submission and vehicle review queries."""

from database import db_transaction, query_all
from app.services import ServiceError
from app.validators import parse_int


def create_review(user_id, booking_id, rating_raw, comment_raw):
    """Allow a customer to review a vehicle after completing a rental."""
    rating = parse_int(rating_raw, "Rating", min_val=1, max_val=5)
    comment = (comment_raw or "").strip()[:1000] or None

    with db_transaction() as (_, cursor):
        cursor.execute(
            """
            SELECT booking_id, user_id, vehicle_id, booking_status
            FROM bookings
            WHERE booking_id = %s
            FOR UPDATE
            """,
            (booking_id,),
        )
        booking = cursor.fetchone()
        if not booking:
            raise ServiceError("Booking not found.", 404)
        if booking["user_id"] != user_id:
            raise ServiceError("You can only review your own completed rentals.", 403)
        if booking["booking_status"] != "completed":
            raise ServiceError("Reviews can only be submitted after the rental is completed.", 409)

        cursor.execute("SELECT review_id FROM reviews WHERE booking_id = %s", (booking_id,))
        if cursor.fetchone():
            raise ServiceError("You have already submitted a review for this booking.", 409)

        cursor.execute(
            """
            INSERT INTO reviews (booking_id, user_id, vehicle_id, rating, comment)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (booking_id, user_id, booking["vehicle_id"], rating, comment),
        )
        review_id = cursor.lastrowid

    return {
        "review_id": review_id,
        "booking_id": booking_id,
        "vehicle_id": booking["vehicle_id"],
        "rating": rating,
        "comment": comment,
    }


def list_vehicle_reviews(vehicle_id):
    """Return customer reviews for a specific vehicle ordered newest first."""
    sql = """
        SELECT
            r.review_id,
            r.booking_id,
            r.rating,
            r.comment,
            r.created_at,
            u.full_name AS customer_name
        FROM reviews r
        JOIN users u ON u.user_id = r.user_id
        WHERE r.vehicle_id = %s
        ORDER BY r.created_at DESC, r.review_id DESC
    """
    return query_all(sql, (vehicle_id,))
