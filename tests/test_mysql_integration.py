"""Live MySQL 8 integration tests for schema constraints, transactions, rollbacks, and concurrency.

Run against a live MySQL 8 server by setting:
  TEST_DB_HOST, TEST_DB_PORT, TEST_DB_USER, TEST_DB_PASSWORD, TEST_DB_NAME
If MySQL 8 is unreachable in the current environment, these tests skip explicitly.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
import os
from pathlib import Path
import threading
import mysql.connector
import pytest

from app import create_app
from app.services import ServiceError, booking_service
from config import TestingConfig
from database import db_transaction, init_pool
from init_db import split_sql_statements


def _mysql_test_config():
    return {
        "host": os.getenv("TEST_DB_HOST", os.getenv("DB_HOST", "127.0.0.1")),
        "port": int(os.getenv("TEST_DB_PORT", os.getenv("DB_PORT", "3306"))),
        "user": os.getenv("TEST_DB_USER", os.getenv("DB_USER", "root")),
        "password": os.getenv("TEST_DB_PASSWORD", os.getenv("DB_PASSWORD", "")),
        "db_name": os.getenv("TEST_DB_NAME", "vehicle_rental_test_db"),
    }


@pytest.fixture(scope="module")
def mysql_app():
    cfg = _mysql_test_config()
    try:
        conn = mysql.connector.connect(
            host=cfg["host"],
            port=cfg["port"],
            user=cfg["user"],
            password=cfg["password"],
            connection_timeout=3,
            autocommit=True,
        )
    except mysql.connector.Error as exc:
        pytest.skip(f"Live MySQL 8 server is not reachable ({exc}); skipping MySQL integration tests.")

    schema_path = Path(__file__).resolve().parent.parent / "database" / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")
    schema_sql = schema_sql.replace("vehicle_rental_db", cfg["db_name"])

    cursor = conn.cursor()
    try:
        cursor.execute(f"DROP DATABASE IF EXISTS `{cfg['db_name']}`")
        for stmt in split_sql_statements(schema_sql):
            cursor.execute(stmt)
    except mysql.connector.Error as exc:
        pytest.skip(
            f"MySQL user '{cfg['user']}' cannot manage test database '{cfg['db_name']}' ({exc}); "
            "set TEST_DB_USER/TEST_DB_PASSWORD with privileges on the test database."
        )
    finally:
        cursor.close()
        conn.close()

    class LiveMySQLTestConfig(TestingConfig):
        DB_HOST = cfg["host"]
        DB_PORT = cfg["port"]
        DB_USER = cfg["user"]
        DB_PASSWORD = cfg["password"]
        DB_NAME = cfg["db_name"]
        DB_POOL_NAME = "velorent_test_pool"
        DB_POOL_SIZE = 6

    app = create_app(LiveMySQLTestConfig)
    with app.app_context():
        app.config["TESTING"] = False
        init_pool(app)
        app.config["TESTING"] = True

    yield app

    # Clean up test database
    cleanup = mysql.connector.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        autocommit=True,
    )
    try:
        cur = cleanup.cursor()
        cur.execute(f"DROP DATABASE IF EXISTS `{cfg['db_name']}`")
        cur.close()
    finally:
        cleanup.close()


@pytest.fixture
def seeded_mysql_ids(mysql_app):
    """Insert fresh customer, admin, and vehicle rows for each MySQL test."""
    with mysql_app.app_context():
        with db_transaction() as (_, cursor):
            cursor.execute("DELETE FROM reviews")
            cursor.execute("DELETE FROM `returns`")
            cursor.execute("DELETE FROM payments")
            cursor.execute("DELETE FROM bookings")
            cursor.execute("DELETE FROM vehicles")
            cursor.execute("DELETE FROM users")

            cursor.execute(
                """
                INSERT INTO users (full_name, email, phone, driver_license_no, password_hash, role, status)
                VALUES
                  ('Test Customer', 'cust@test.local', '+91-9800000010', 'DL-TEST-01', 'scrypt:dummy', 'customer', 'active'),
                  ('Second Customer', 'cust2@test.local', '+91-9800000011', 'DL-TEST-02', 'scrypt:dummy', 'customer', 'active')
                """
            )
            cursor.execute("SELECT user_id FROM users WHERE email = 'cust@test.local'")
            cust1 = cursor.fetchone()["user_id"]
            cursor.execute("SELECT user_id FROM users WHERE email = 'cust2@test.local'")
            cust2 = cursor.fetchone()["user_id"]

            cursor.execute(
                """
                INSERT INTO vehicles (
                    vehicle_type, brand, model, year, registration_number, category,
                    fuel_type, transmission, seating_capacity, daily_rate, security_deposit, status
                ) VALUES ('car', 'Toyota', 'Camry', 2025, 'KA-99-TEST-1', 'Sedan', 'hybrid', 'automatic', 5, 100.00, 300.00, 'available')
                """
            )
            vid = cursor.lastrowid
        return {"cust1": cust1, "cust2": cust2, "vehicle_id": vid}


def test_mysql_constraints_and_fk_restrict(mysql_app, seeded_mysql_ids):
    """Verify MySQL 8 CHECK constraints and ON DELETE RESTRICT foreign keys."""
    with mysql_app.app_context():
        # Negative daily_rate violates chk_vehicles_daily_rate
        with pytest.raises(mysql.connector.Error):
            with db_transaction() as (_, cursor):
                cursor.execute(
                    """
                    INSERT INTO vehicles (
                        vehicle_type, brand, model, year, registration_number, category,
                        fuel_type, transmission, seating_capacity, daily_rate, security_deposit, status
                    ) VALUES ('bike', 'Test', 'BadRate', 2025, 'KA-99-BAD-1', 'Sport', 'petrol', 'manual', 2, -10.00, 0.00, 'available')
                    """
                )

        # Create valid booking and verify vehicle cannot be deleted (ON DELETE RESTRICT)
        d1 = (date.today() + timedelta(days=2)).isoformat()
        d2 = (date.today() + timedelta(days=4)).isoformat()
        booking_service.create_booking(
            seeded_mysql_ids["cust1"], seeded_mysql_ids["vehicle_id"], d1, d2, "card"
        )

        with pytest.raises(mysql.connector.IntegrityError):
            with db_transaction() as (_, cursor):
                cursor.execute(
                    "DELETE FROM vehicles WHERE vehicle_id = %s",
                    (seeded_mysql_ids["vehicle_id"],),
                )


def test_mysql_transaction_rollback(mysql_app, seeded_mysql_ids):
    """Verify InnoDB transaction rolls back completely on mid-transaction failure."""
    with mysql_app.app_context():
        with pytest.raises(RuntimeError):
            with db_transaction() as (_, cursor):
                cursor.execute(
                    """
                    INSERT INTO vehicles (
                        vehicle_type, brand, model, year, registration_number, category,
                        fuel_type, transmission, seating_capacity, daily_rate, security_deposit, status
                    ) VALUES ('bike', 'Rollback', 'Bike', 2025, 'KA-99-RB-1', 'Cruiser', 'petrol', 'manual', 2, 50.00, 100.00, 'available')
                    """
                )
                raise RuntimeError("Force rollback")

        with db_transaction() as (_, cursor):
            cursor.execute("SELECT vehicle_id FROM vehicles WHERE registration_number = 'KA-99-RB-1'")
            assert cursor.fetchone() is None


def test_mysql_simultaneous_booking_prevention(mysql_app, seeded_mysql_ids):
    """Verify concurrent threads attempting overlapping bookings on the same vehicle serialize cleanly."""
    d1 = (date.today() + timedelta(days=3)).isoformat()
    d2 = (date.today() + timedelta(days=5)).isoformat()
    barrier = threading.Barrier(2)

    def attempt_booking(user_id):
        with mysql_app.app_context():
            barrier.wait(timeout=5)
            try:
                booking = booking_service.create_booking(
                    user_id, seeded_mysql_ids["vehicle_id"], d1, d2, "card"
                )
                return ("ok", booking["booking_id"])
            except ServiceError as exc:
                return ("conflict", exc.status_code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(attempt_booking, seeded_mysql_ids["cust1"])
        f2 = pool.submit(attempt_booking, seeded_mysql_ids["cust2"])
        results = sorted([f1.result(), f2.result()], key=lambda x: x[0])

    assert results[0][0] == "conflict" and results[0][1] == 409
    assert results[1][0] == "ok"
