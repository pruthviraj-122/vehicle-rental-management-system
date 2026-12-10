"""Public and customer HTML page routes."""

from datetime import date, timedelta
from flask import Blueprint, abort, redirect, render_template, url_for
from app.auth import current_user, login_required
from database import serialize_row, serialize_rows
from app.services import review_service, vehicle_service

main_bp = Blueprint("main", __name__)


@main_bp.route("/", methods=["GET"])
def index():
    vehicles = serialize_rows(vehicle_service.list_vehicles())
    today_str = date.today().isoformat()
    tomorrow_str = (date.today() + timedelta(days=1)).isoformat()
    return render_template(
        "index.html",
        vehicles=vehicles,
        today=today_str,
        tomorrow=tomorrow_str,
    )


@main_bp.route("/vehicles/<int:vehicle_id>", methods=["GET"])
def vehicle_detail(vehicle_id):
    vehicle = vehicle_service.get_vehicle_by_id(vehicle_id)
    if not vehicle:
        abort(404)
    reviews = serialize_rows(review_service.list_vehicle_reviews(vehicle_id))
    today_str = date.today().isoformat()
    tomorrow_str = (date.today() + timedelta(days=1)).isoformat()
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
    user = current_user()
    if user and user["role"] == "admin":
        return redirect(url_for("admin.dashboard"))
    return render_template("customer/dashboard.html")


@main_bp.route("/bookings", methods=["GET"])
@login_required
def booking_history():
    user = current_user()
    if user and user["role"] == "admin":
        return redirect(url_for("admin.dashboard"))
    return render_template("customer/bookings.html")


@main_bp.route("/payments", methods=["GET"])
@login_required
def payment_history():
    user = current_user()
    if user and user["role"] == "admin":
        return redirect(url_for("admin.dashboard"))
    return render_template("customer/payments.html")
