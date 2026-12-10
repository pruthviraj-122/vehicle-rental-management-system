"""Authentication helpers, password hashing, CSRF protection, and role-based access decorators."""

import hmac
import secrets
from functools import wraps
from flask import session, redirect, url_for, request, jsonify, flash
from werkzeug.security import generate_password_hash, check_password_hash
from database import query_one


def hash_password(plain_password):
    """Hash a plaintext password using Werkzeug's secure hashing."""
    return generate_password_hash(plain_password)


def verify_password(password_hash, plain_password):
    """Verify a plaintext password against a stored password hash."""
    if not password_hash or not plain_password:
        return False
    return check_password_hash(password_hash, plain_password)


def get_csrf_token():
    """Return or initialize the per-session CSRF token."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf_token(submitted_token):
    """Verify a submitted CSRF token against the active session token."""
    session_token = session.get("_csrf_token")
    if not session_token or not submitted_token:
        return False
    return hmac.compare_digest(str(session_token), str(submitted_token))


def set_user_session(user):
    """Store authenticated user metadata in the Flask session."""
    csrf_token = session.get("_csrf_token")
    session.clear()
    session.permanent = True
    if csrf_token:
        session["_csrf_token"] = csrf_token
    session["user_id"] = user["user_id"]
    session["full_name"] = user["full_name"]
    session["email"] = user["email"]
    session["role"] = user["role"]


def clear_user_session():
    """Clear the current user session."""
    session.clear()


def current_user():
    """Return current session user dictionary or None if unauthenticated."""
    if "user_id" not in session:
        return None
    return {
        "user_id": session["user_id"],
        "full_name": session.get("full_name"),
        "email": session.get("email"),
        "role": session.get("role"),
    }


def _is_api_request():
    return request.path.startswith("/api/") or request.is_json


def verify_active_session_user():
    """Verify the session user still exists and is active in the database."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    db_user = query_one(
        "SELECT user_id, role, status FROM users WHERE user_id = %s",
        (user_id,),
    )
    if not db_user or db_user["status"] != "active":
        session.clear()
        return None
    session["role"] = db_user["role"]
    return db_user


def login_required(view):
    """Require an authenticated, active user session for a route."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        db_user = verify_active_session_user()
        if not db_user:
            if _is_api_request():
                return jsonify({"error": "Authentication required."}), 401
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login_page", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def role_required(*allowed_roles):
    """Require an authenticated, active user whose role is in allowed_roles."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            db_user = verify_active_session_user()
            if not db_user:
                if _is_api_request():
                    return jsonify({"error": "Authentication required."}), 401
                flash("Please log in to continue.", "warning")
                return redirect(url_for("auth.login_page", next=request.path))
            if db_user["role"] not in allowed_roles:
                if _is_api_request():
                    return jsonify({"error": "Insufficient permissions for this resource."}), 403
                flash("You do not have permission to access this page.", "danger")
                return redirect(url_for("main.index"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def admin_required(view):
    """Require an authenticated, active admin user session for a route."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        db_user = verify_active_session_user()
        if not db_user:
            if _is_api_request():
                return jsonify({"error": "Authentication required."}), 401
            flash("Admin authentication required.", "warning")
            return redirect(url_for("auth.login_page", next=request.path))
        if db_user["role"] != "admin":
            if _is_api_request():
                return jsonify({"error": "Administrator privileges required."}), 403
            flash("You do not have permission to access the admin area.", "danger")
            return redirect(url_for("main.index"))
        return view(*args, **kwargs)
    return wrapped
