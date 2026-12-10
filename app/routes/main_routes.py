"""Public and customer HTML page routes."""

from flask import Blueprint, abort, jsonify, redirect, render_template, url_for
from app.auth import current_user, login_required
from app.routes import default_date_window
from database import serialize_row, serialize_rows
from app.services import review_service, vehicle_service

main_bp = Blueprint("main", __name__)


@main_bp.route("/health", methods=["GET"])
def health_check():
    """Lightweight liveness endpoint for deployment health checks."""
    return jsonify({"status": "ok"}), 200


def _render_customer_page(template_name):
    """Render a customer portal template or redirect admins to the admin dashboard."""
    user = current_user()
    if user and user["role"] == "admin":
        return redirect(url_for("admin.dashboard"))
    return render_template(template_name)


@main_bp.route("/", methods=["GET"])
def index():
    """Render the public vehicle catalog landing page."""
    vehicles = serialize_rows(vehicle_service.list_vehicles())
    today_str, tomorrow_str = default_date_window()
    return render_template(
        "index.html",
        vehicles=vehicles,
        today=today_str,
        tomorrow=tomorrow_str,
    )


@main_bp.route("/vehicles/<int:vehicle_id>", methods=["GET"])
def vehicle_detail(vehicle_id):
    """Render detailed specifications, reviews, and booking form for a vehicle."""
    vehicle = vehicle_service.get_vehicle_by_id(vehicle_id)
    if not vehicle:
        abort(404)
    reviews = serialize_rows(review_service.list_vehicle_reviews(vehicle_id))
    today_str, tomorrow_str = default_date_window()
    return render_template(
        "vehicle_detail.html",
        vehicle=serialize_row(vehicle),
        reviews=reviews,
        today=today_str,
        tomorrow=tomorrow_str,
    )


@main_bp.route("/dashboard", methods=["GET"])
@login_required
def customer_dashboard():
    """Render the authenticated customer overview dashboard."""
    return _render_customer_page("customer/dashboard.html")


@main_bp.route("/bookings", methods=["GET"])
@login_required
def booking_history():
    """Render the customer's booking history page."""
    return _render_customer_page("customer/bookings.html")


@main_bp.route("/payments", methods=["GET"])
@login_required
def payment_history():
    """Render the customer's payment history page."""
    return _render_customer_page("customer/payments.html")
