"""Application configuration loaded from environment variables."""

import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Base configuration for VeloRent Vehicle Rental Management System."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-velorent-change-in-production")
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


class TestingConfig(Config):
    """Configuration used during automated tests."""

    TESTING = True
    SECRET_KEY = "test-secret-key"
