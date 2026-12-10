"""Application configuration loaded from environment variables."""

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
    """Base configuration for VeloRent Vehicle Rental Management System."""

    SECRET_KEY = os.getenv("SECRET_KEY")
    CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "vehicle_rental_db")
    DB_POOL_NAME = os.getenv("DB_POOL_NAME", "velorent_pool")
    DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "10"))

    @staticmethod
    def validate_security(config_mapping):
        """Ensure a strong environment-provided SECRET_KEY is configured outside testing."""
        if config_mapping.get("TESTING"):
            return
        secret = (config_mapping.get("SECRET_KEY") or "").strip()
        if not secret or secret.lower() in INSECURE_SECRET_PLACEHOLDERS or len(secret) < 16:
            raise RuntimeError(
                "SECRET_KEY environment variable must be set to a strong random value "
                "(at least 16 characters) when not running in TESTING mode."
            )


class TestingConfig(Config):
    """Configuration used during automated tests."""

    TESTING = True
    CSRF_ENABLED = False
    SECRET_KEY = "test-secret-key-for-automated-suite"
