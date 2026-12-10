"""Administrator dashboard page and protected admin management APIs."""

from flask import Blueprint, jsonify, render_template, request
from app.auth import admin_required, current_user
from app.routes import get_request_payload
from database import serialize_row, serialize_rows
from app.services import (
    ServiceError,
    admin_service,
    booking_service,
    payment_service,
    return_service,
    vehicle_service,
)
from app.validators import ValidationError

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/admin", methods=["GET"])
@admin_required
def dashboard():
    """Render the administrator operations dashboard."""
    return render_template("admin/dashboard.html")


@admin_bp.route("/api/admin/stats", methods=["GET"])
@admin_required
def api_stats():
    """Return aggregated KPIs, revenue totals, and top-performing vehicles."""
    stats = admin_service.get_dashboard_stats()
    return jsonify(
        {
            "vehicles": serialize_row(stats["vehicles"]),
            "customers": serialize_row(stats["customers"]),
            "bookings": serialize_row(stats["bookings"]),
            "revenue": serialize_row(stats["revenue"]),
            "top_vehicles": serialize_rows(stats["top_vehicles"]),
        }
    )


@admin_bp.route("/api/admin/vehicles", methods=["GET"])
@admin_required
def api_list_vehicles():
    """List all vehicles for admin management with optional attribute filters."""
    filters = {
        "vehicle_type": request.args.get("vehicle_type"),
        "category": request.args.get("category"),
        "status": request.args.get("status"),
        "search": request.args.get("search"),
    }
    try:
        vehicles = vehicle_service.list_vehicles(filters=filters, include_unavailable=True)
        return jsonify({"vehicles": serialize_rows(vehicles)})
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400


@admin_bp.route("/api/admin/categories", methods=["GET"])
@admin_required
def api_list_categories():
    """List vehicle categories with total and available counts."""
    categories = vehicle_service.list_vehicle_categories()
    return jsonify({"categories": serialize_rows(categories)})


@admin_bp.route("/api/admin/vehicles", methods=["POST"])
@admin_required
def api_create_vehicle():
    """Create a new vehicle record."""
    try:
        vehicle = vehicle_service.create_vehicle(get_request_payload())
        return jsonify({"message": "Vehicle added successfully.", "vehicle": serialize_row(vehicle)}), 201
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@admin_bp.route("/api/admin/vehicles/<int:vehicle_id>", methods=["GET"])
@admin_required
def api_get_vehicle(vehicle_id):
    """Fetch a single vehicle record for admin inspection."""
    vehicle = vehicle_service.get_vehicle_by_id(vehicle_id)
    if not vehicle:
        return jsonify({"error": "Vehicle not found."}), 404
    return jsonify({"vehicle": serialize_row(vehicle)})


@admin_bp.route("/api/admin/vehicles/<int:vehicle_id>", methods=["PUT", "POST"])
@admin_required
def api_update_vehicle(vehicle_id):
    """Update an existing vehicle record."""
    try:
        vehicle = vehicle_service.update_vehicle(vehicle_id, get_request_payload())
        return jsonify({"message": "Vehicle updated successfully.", "vehicle": serialize_row(vehicle)})
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@admin_bp.route("/api/admin/vehicles/<int:vehicle_id>", methods=["DELETE"])
@admin_required
def api_delete_vehicle(vehicle_id):
    """Delete a vehicle that has no associated bookings."""
    try:
        vehicle_service.delete_vehicle(vehicle_id)
        return jsonify({"message": "Vehicle deleted successfully."})
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@admin_bp.route("/api/admin/vehicles/<int:vehicle_id>/status", methods=["PATCH", "POST"])
@admin_required
def api_update_vehicle_status(vehicle_id):
    """Update a vehicle's operational status."""
    data = get_request_payload()
    try:
        result = vehicle_service.update_vehicle_status(vehicle_id, data.get("status"))
        return jsonify({"message": f"Vehicle status updated to {result['status']}.", "vehicle": result})
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@admin_bp.route("/api/admin/customers", methods=["GET"])
@admin_required
def api_list_customers():
    """List all customer accounts and spend summaries."""
    customers = admin_service.list_customers()
    return jsonify({"customers": serialize_rows(customers)})


@admin_bp.route("/api/admin/customers/<int:user_id>/status", methods=["PATCH", "POST"])
@admin_required
def api_update_customer_status(user_id):
    """Activate or deactivate a customer account."""
    data = get_request_payload()
    try:
        result = admin_service.update_customer_status(user_id, data.get("status"))
        return jsonify({"message": "Customer status updated.", "customer": result})
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@admin_bp.route("/api/admin/customers/<int:user_id>/bookings", methods=["GET"])
@admin_required
def api_customer_bookings(user_id):
    """Return a customer's profile and booking history."""
    try:
        data = admin_service.get_customer_bookings(user_id)
        return jsonify(
            {
                "customer": serialize_row(data["customer"]),
                "bookings": serialize_rows(data["bookings"]),
            }
        )
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@admin_bp.route("/api/admin/bookings", methods=["GET"])
@admin_required
def api_list_bookings():
    """List all bookings with optional status filtering."""
    status_filter = request.args.get("status")
    try:
        bookings = booking_service.list_all_bookings(status_filter=status_filter)
        return jsonify({"bookings": serialize_rows(bookings)})
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400


@admin_bp.route("/api/admin/bookings/<int:booking_id>", methods=["GET"])
@admin_required
def api_booking_details(booking_id):
    """Return full booking, customer, payment, and return inspection details."""
    try:
        details = booking_service.get_admin_booking_details(booking_id)
        return jsonify(
            {
                "booking": serialize_row(details["booking"]),
                "payments": serialize_rows(details["payments"]),
                "return_record": serialize_row(details["return_record"]),
            }
        )
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@admin_bp.route("/api/admin/bookings/<int:booking_id>/action", methods=["POST"])
@admin_required
def api_booking_action(booking_id):
    """Transition booking status (approve, reject, or activate)."""
    data = get_request_payload()
    try:
        result = booking_service.update_booking_status(
            booking_id=booking_id,
            action=data.get("action"),
            reason=data.get("reason"),
        )
        return jsonify({"message": f"Booking {result['booking_status']}.", "booking": result})
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@admin_bp.route("/api/admin/bookings/<int:booking_id>/cancel", methods=["POST"])
@admin_required
def api_admin_cancel_booking(booking_id):
    """Cancel an eligible booking on behalf of an administrator."""
    admin = current_user()
    data = get_request_payload()
    try:
        result = booking_service.cancel_booking(
            booking_id=booking_id,
            actor_user_id=admin["user_id"],
            actor_role="admin",
            reason=data.get("reason") or "Cancelled by administrator",
        )
        return jsonify({"message": "Booking cancelled.", "booking": result})
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@admin_bp.route("/api/admin/payments", methods=["GET"])
@admin_required
def api_list_payments():
    """List all payments with optional status filtering."""
    status_filter = request.args.get("status")
    try:
        payments = payment_service.list_all_payments(status_filter=status_filter)
        return jsonify({"payments": serialize_rows(payments)})
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400


@admin_bp.route("/api/admin/payments/<int:payment_id>", methods=["PATCH", "POST"])
@admin_required
def api_update_payment(payment_id):
    """Update a payment record's status."""
    data = get_request_payload()
    try:
        result = payment_service.update_payment_status(payment_id, data.get("payment_status"))
        return jsonify({"message": "Payment updated.", "payment": result})
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@admin_bp.route("/api/admin/returns", methods=["GET"])
@admin_required
def api_list_returns():
    """List all processed vehicle return records."""
    returns = return_service.list_all_returns()
    return jsonify({"returns": serialize_rows(returns)})


@admin_bp.route("/api/admin/returns/<int:booking_id>/preview", methods=["GET"])
@admin_required
def api_preview_return(booking_id):
    """Preview overdue days and suggested late fee for a pending return."""
    actual_return_date = request.args.get("actual_return_date")
    try:
        preview = return_service.preview_return(booking_id, actual_return_date)
        return jsonify({"preview": preview})
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code


@admin_bp.route("/api/admin/returns/<int:booking_id>", methods=["POST"])
@admin_required
def api_process_return(booking_id):
    """Record a vehicle return inspection, settle fees, and complete the booking."""
    admin = current_user()
    data = get_request_payload()
    try:
        result = return_service.process_return(booking_id, admin["user_id"], data)
        return jsonify({"message": "Vehicle return processed successfully.", "return_record": result}), 201
    except ValidationError as err:
        return jsonify({"error": str(err)}), 400
    except ServiceError as err:
        return jsonify({"error": err.message}), err.status_code
