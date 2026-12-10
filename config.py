
import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

INSECURE_SECRET_PLACEHOLDERS = {
    "",
    "change-this-to-a-strong-random-secret-key",
    "dev-velorent-change-in-production",
    "secret",
    "dev",
}


class Config:
    """Base configuration for VeloRent."""

    SECRET_KEY = os.getenv("SECRET_KEY", "")

    CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = (
        os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    )
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    DB_HOST = os.getenv("DB_HOST") or os.getenv("MYSQLHOST", "127.0.0.1")
    DB_PORT = int(os.getenv("DB_PORT") or os.getenv("MYSQLPORT", "3306"))
    DB_USER = os.getenv("DB_USER") or os.getenv("MYSQLUSER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD") or os.getenv("MYSQLPASSWORD", "")
    DB_NAME = os.getenv("DB_NAME") or os.getenv("MYSQLDATABASE", "vehicle_rental_db")

    DB_POOL_NAME = os.getenv("DB_POOL_NAME", "velorent_pool")
    DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "10"))

    @staticmethod
    def validate_security(config_mapping):
        """Validate the Flask secret key."""
        if config_mapping.get("TESTING"):
            return

        secret = (config_mapping.get("SECRET_KEY") or "").strip()

        if (
            not secret
            or secret.lower() in INSECURE_SECRET_PLACEHOLDERS
            or len(secret) < 16
        ):
            raise RuntimeError(
                "SECRET_KEY environment variable must be set to a strong "
                "random value (at least 16 characters)."
            )


class TestingConfig(Config):
    """Configuration used during automated tests."""

    TESTING = True
    CSRF_ENABLED = False
    SECRET_KEY = "test-secret-key-for-automated-tests"

