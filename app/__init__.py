"""Flask application factory, security middleware, and error handlers."""

from pathlib import Path
import mysql.connector
from flask import Flask, flash, jsonify, redirect, render_template, request, session
from werkzeug.exceptions import BadRequest
from config import Config
from app.auth import current_user, get_csrf_token, validate_csrf_token
from database import close_db, init_pool
from app.routes.admin_routes import admin_bp
from app.routes.auth_routes import auth_bp
from app.routes.customer_routes import customer_bp
from app.routes.main_routes import main_bp


BASE_DIR = Path(__file__).resolve().parent.parent
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def create_app(config_class=Config):
    """Create and configure the Flask application instance."""
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )
    app.config.from_object(config_class)
    Config.validate_security(app.config)

    if not app.config.get("TESTING"):
        try:
            init_pool(app)
        except Exception as exc:
            # Allow app creation even if DB starts later; requests handle connection errors cleanly.
            app.logger.warning("Initial MySQL pool setup deferred: %s", exc)

    app.teardown_appcontext(close_db)

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(customer_bp)
    app.register_blueprint(admin_bp)

    @app.context_processor
    def inject_globals():
        return {
            "current_user": current_user(),
            "csrf_token": get_csrf_token,
        }

    @app.before_request
    def enforce_csrf():
        if not app.config.get("CSRF_ENABLED", True):
            return None
        if request.method not in UNSAFE_METHODS:
            return None
        # Validate CSRF for all HTML form submissions and authenticated browser mutations.
        if not request.is_json or session.get("user_id"):
            token = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token")
            if not validate_csrf_token(token):
                msg = "Invalid or missing security token. Please refresh and try again."
                if request.path.startswith("/api/") or request.is_json:
                    return jsonify({"error": msg}), 403
                flash(msg, "danger")
                return redirect(request.referrer or request.url), 403
        return None

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @app.errorhandler(BadRequest)
    def bad_request(err):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": "Invalid or malformed request payload."}), 400
        return render_template("error.html", code=400, message="Bad request."), 400

    @app.errorhandler(mysql.connector.Error)
    def handle_db_error(err):
        app.logger.exception("Database error occurred: %s", err)
        conn_errnos = {2002, 2003, 2005, 2006, 2013}
        if isinstance(err, (mysql.connector.InterfaceError, mysql.connector.PoolError)) or getattr(err, "errno", None) in conn_errnos:
            msg = "Database service is temporarily unavailable. Please try again shortly."
            code = 503
        else:
            msg = "A database operation error occurred."
            code = 500
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": msg}), code
        return render_template("error.html", code=code, message=msg), code

    @app.errorhandler(404)
    def not_found(err):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": "Resource not found."}), 404
        return render_template("error.html", code=404, message="The requested page could not be found."), 404

    @app.errorhandler(405)
    def method_not_allowed(err):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": "Method not allowed for this endpoint."}), 405
        return render_template("error.html", code=405, message="Method not allowed."), 405

    @app.errorhandler(500)
    def server_error(err):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": "An internal server error occurred."}), 500
        return render_template("error.html", code=500, message="Something went wrong on the server."), 500

    return app
