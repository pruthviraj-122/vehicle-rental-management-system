"""Authentication routes for registration, login, logout, and session inspection."""

import mysql.connector
from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from app.auth import (
    clear_user_session,
    current_user,
    hash_password,
    set_user_session,
    verify_active_session_user,
    verify_password,
)
from app.routes import get_request_payload
from database import db_transaction, query_one
from app.validators import (
    ValidationError,
    require_non_empty,
    validate_email,
    validate_password,
    validate_phone,
)

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET"])
def login_page():
    """Render the sign-in page or redirect already authenticated users."""
    if current_user():
        if current_user()["role"] == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("main.customer_dashboard"))
    return render_template("login.html", next_url=request.args.get("next", ""))


@auth_bp.route("/login", methods=["POST"])
def login_submit():
    """Authenticate a user via email and password and establish a session."""
    data = get_request_payload()
    next_url = (data.get("next") or request.args.get("next") or "").strip()
    try:
        email = validate_email(data.get("email"))
        password = require_non_empty(data.get("password"), "Password", 128)
    except ValidationError as err:
        if request.is_json:
            return jsonify({"error": str(err)}), 400
        flash(str(err), "danger")
        return render_template("login.html", email=data.get("email", ""), next_url=next_url), 400

    user = query_one(
        """
        SELECT user_id, full_name, email, password_hash, role, status
        FROM users
        WHERE email = %s
        """,
        (email,),
    )

    if not user or not verify_password(user["password_hash"], password):
        msg = "Invalid email or password."
        if request.is_json:
            return jsonify({"error": msg}), 401
        flash(msg, "danger")
        return render_template("login.html", email=email, next_url=next_url), 401

    if user["status"] != "active":
        msg = "Your account is inactive. Please contact support."
        if request.is_json:
            return jsonify({"error": msg}), 403
        flash(msg, "danger")
        return render_template("login.html", email=email, next_url=next_url), 403

    set_user_session(user)

    if next_url and next_url.startswith("/") and not next_url.startswith("//") and not next_url.startswith("/\\"):
        target = next_url
    elif user["role"] == "admin":
        target = url_for("admin.dashboard")
    else:
        target = url_for("main.customer_dashboard")

    if request.is_json:
        return jsonify({"message": "Logged in successfully.", "user": current_user(), "redirect": target})

    flash(f"Welcome back, {user['full_name']}!", "success")
    return redirect(target)


@auth_bp.route("/register", methods=["GET"])
def register_page():
    """Render customer registration page or redirect already authenticated users."""
    user = current_user()
    if user:
        if user["role"] == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("main.customer_dashboard"))
    return render_template("register.html")


@auth_bp.route("/register", methods=["POST"])
def register_submit():
    """Register a new customer account with validated fields and hashed password."""
    data = get_request_payload()
    try:
        full_name = require_non_empty(data.get("full_name"), "Full name", 100, min_len=2)
        email = validate_email(data.get("email"))
        phone = validate_phone(data.get("phone"))
        driver_license_no = (data.get("driver_license_no") or "").strip().upper() or None
        if driver_license_no and (len(driver_license_no) < 3 or len(driver_license_no) > 50):
            raise ValidationError("Driver license number must be between 3 and 50 characters.")
        password = validate_password(data.get("password"))
        confirm_password = data.get("confirm_password")
        if confirm_password is not None and password != str(confirm_password):
            raise ValidationError("Passwords do not match.")
    except ValidationError as err:
        if request.is_json:
            return jsonify({"error": str(err)}), 400
        flash(str(err), "danger")
        return render_template("register.html", form_data=data), 400

    pw_hash = hash_password(password)

    try:
        with db_transaction() as (_, cursor):
            cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                raise ValidationError("An account with this email already exists.")
            if driver_license_no:
                cursor.execute(
                    "SELECT user_id FROM users WHERE driver_license_no = %s",
                    (driver_license_no,),
                )
                if cursor.fetchone():
                    raise ValidationError("This driver license number is already registered.")

            cursor.execute(
                """
                INSERT INTO users (full_name, email, phone, driver_license_no, password_hash, role, status)
                VALUES (%s, %s, %s, %s, %s, 'customer', 'active')
                """,
                (full_name, email, phone, driver_license_no, pw_hash),
            )
            user_id = cursor.lastrowid
    except ValidationError as err:
        if request.is_json:
            return jsonify({"error": str(err)}), 409
        flash(str(err), "danger")
        return render_template("register.html", form_data=data), 409
    except mysql.connector.IntegrityError:
        msg = "Email or driver license number is already registered."
        if request.is_json:
            return jsonify({"error": msg}), 409
        flash(msg, "danger")
        return render_template("register.html", form_data=data), 409

    user_obj = {
        "user_id": user_id,
        "full_name": full_name,
        "email": email,
        "role": "customer",
    }
    set_user_session(user_obj)

    if request.is_json:
        return jsonify(
            {
                "message": "Registration successful.",
                "user": user_obj,
                "redirect": url_for("main.customer_dashboard"),
            }
        ), 201

    flash("Account created successfully! Welcome to VeloRent.", "success")
    return redirect(url_for("main.customer_dashboard"))


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():
    """Clear the active session and redirect or return JSON confirmation."""
    clear_user_session()
    if request.is_json:
        return jsonify({"message": "Logged out successfully."})
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))


@auth_bp.route("/api/auth/me", methods=["GET"])
def api_me():
    """Return the active authenticated user's session profile."""
    if not verify_active_session_user():
        return jsonify({"error": "Not authenticated."}), 401
    return jsonify({"user": current_user()})
