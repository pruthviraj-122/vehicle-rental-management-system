"""Customer REST API endpoints for vehicles, availability, bookings, payments, and reviews."""

from flask import Blueprint, jsonify, request
from app.auth import current_user, login_required
from app.routes import get_request_payload
from database import serialize_row, serialize_rows
from app.services import (
    ServiceError,
    booking_service,
    payment_service,
    review_service,
    vehicle_service,
)
from app.validators import ValidationError, parse_int

customer_bp = Blueprint("customer", __name__, url_prefix="/api")


@customer_bp.route("/vehicles", methods=["GET"])
def api_list_vehicles():
    """List available vehicles matching optional search, attribute, and date filters."""
    try:
        filters = {
            "vehicle_type": request.args.get("vehicle_type"),
            "search": request.args.get("search"),
            "category": request.args.get("category"),
            "fuel_type": request.args.get("fuel_type"),
            "transmission": request.args.get("transmission"),
            "max_rate": request.args.get("max_rate"),
            "start_date": request.args.get("start_date"),
            "end_date": request.args.get("end_date"),
            "sort": request.args.get("sort"),
        }
        vehicles = vehicle_service.list_vehicles(filters=filters)
        return jsonify({"vehicles": serialize_rows(vehicles)})
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@customer_bp.route("/vehicles/<int:vehicle_id>", methods=["GET"])
def api_get_vehicle(vehicle_id):
    """Return details and reviews for a single vehicle."""
    vehicle = vehicle_service.get_vehicle_by_id(vehicle_id)
    if not vehicle:
        return jsonify({"error": "Vehicle not found."}), 404
    reviews = review_service.list_vehicle_reviews(vehicle_id)
    return jsonify({"vehicle": serialize_row(vehicle), "reviews": serialize_rows(reviews)})


@customer_bp.route("/vehicles/<int:vehicle_id>/reviews", methods=["GET"])
def api_vehicle_reviews(vehicle_id):
    """Return verified customer reviews for a vehicle."""
    vehicle = vehicle_service.get_vehicle_by_id(vehicle_id)
    if not vehicle:
        return jsonify({"error": "Vehicle not found."}), 404
    reviews = review_service.list_vehicle_reviews(vehicle_id)
    return jsonify({"reviews": serialize_rows(reviews)})


@customer_bp.route("/vehicles/<int:vehicle_id>/availability", methods=["GET"])
def api_check_availability(vehicle_id):
    """Check date-range availability and calculate rental pricing for a vehicle."""
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    try:
        result = vehicle_service.check_vehicle_availability(vehicle_id, start_date, end_date)
        return jsonify(result)
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@customer_bp.route("/bookings", methods=["GET"])
@login_required
def api_my_bookings():
    """Return all bookings belonging to the authenticated customer."""
    user = current_user()
    bookings = booking_service.list_user_bookings(user["user_id"])
    return jsonify({"bookings": serialize_rows(bookings)})


@customer_bp.route("/bookings/<int:booking_id>", methods=["GET"])
@login_required
def api_get_booking(booking_id):
    """Return details for a single booking owned by the current user (or any for admin)."""
    user = current_user()
    try:
        booking = booking_service.get_booking_by_id(booking_id, user["user_id"], user["role"])
        return jsonify({"booking": serialize_row(booking)})
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@customer_bp.route("/bookings", methods=["POST"])
@login_required
def api_create_booking():
    """Create a transactional booking and initial payment record."""
    user = current_user()
    data = get_request_payload()
    try:
        vehicle_id = parse_int(data.get("vehicle_id"), "vehicle_id", min_val=1)
        booking = booking_service.create_booking(
            user_id=user["user_id"],
            vehicle_id=vehicle_id,
            start_str=data.get("start_date"),
            end_str=data.get("end_date"),
            payment_method=data.get("payment_method", "card"),
            pickup_location=data.get("pickup_location"),
            notes=data.get("notes"),
        )
        return jsonify({"message": "Booking created successfully.", "booking": booking}), 201
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@customer_bp.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
@login_required
def api_cancel_booking(booking_id):
    """Cancel an eligible booking and update associated payment records."""
    user = current_user()
    data = get_request_payload()
    try:
        result = booking_service.cancel_booking(
            booking_id=booking_id,
            actor_user_id=user["user_id"],
            actor_role=user["role"],
            reason=data.get("reason"),
        )
        return jsonify({"message": "Booking cancelled successfully.", "booking": result})
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@customer_bp.route("/payments", methods=["GET"])
@login_required
def api_my_payments():
    """Return all payment records belonging to the authenticated customer."""
    user = current_user()
    payments = payment_service.list_user_payments(user["user_id"])
    return jsonify({"payments": serialize_rows(payments)})


@customer_bp.route("/reviews", methods=["POST"])
@login_required
def api_submit_review():
    """Submit a customer rating and review for a completed rental."""
    user = current_user()
    data = get_request_payload()
    try:
        booking_id = parse_int(data.get("booking_id"), "booking_id", min_val=1)
        review = review_service.create_review(
            user_id=user["user_id"],
            booking_id=booking_id,
            rating_raw=data.get("rating"),
            comment_raw=data.get("comment"),
        )
        return jsonify({"message": "Thank you for your review!", "review": review}), 201
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code
