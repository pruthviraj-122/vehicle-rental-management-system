"""MySQL 8 connection pooling and transaction management."""

from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
import logging
from flask import current_app, g
import mysql.connector
from mysql.connector import pooling


logger = logging.getLogger(__name__)
_pool = None


def init_pool(app):
    """Initialize or reset the MySQL connection pool using app configuration."""
    global _pool
    if app.config.get("TESTING"):
        _pool = None
        return None
    _pool = pooling.MySQLConnectionPool(
        pool_name=app.config["DB_POOL_NAME"],
        pool_size=app.config["DB_POOL_SIZE"],
        pool_reset_session=True,
        host=app.config["DB_HOST"],
        port=app.config["DB_PORT"],
        user=app.config["DB_USER"],
        password=app.config["DB_PASSWORD"],
        database=app.config["DB_NAME"],
        charset="utf8mb4",
        collation="utf8mb4_unicode_ci",
        autocommit=False,
    )
    return _pool


def get_connection():
    """Obtain a MySQL connection from the pool (or create one if pool isn't initialized)."""
    global _pool
    if _pool is None:
        init_pool(current_app)
    if _pool is not None:
        return _pool.get_connection()
    return mysql.connector.connect(
        host=current_app.config["DB_HOST"],
        port=current_app.config["DB_PORT"],
        user=current_app.config["DB_USER"],
        password=current_app.config["DB_PASSWORD"],
        database=current_app.config["DB_NAME"],
        charset="utf8mb4",
        collation="utf8mb4_unicode_ci",
        autocommit=False,
    )


def get_db():
    """Return a request-scoped database connection."""
    if "db_conn" not in g:
        g.db_conn = get_connection()
    return g.db_conn


def close_db(exception=None):
    """Close request-scoped database connection on teardown."""
    conn = g.pop("db_conn", None)
    if conn is not None:
        try:
            conn.close()
        except Exception as exc:
            logger.debug("Error closing request DB connection: %s", exc)


@contextmanager
def db_transaction(dictionary=True):
    """Execute database operations inside an explicit atomic transaction.

    Commits on success and rolls back on any error. Always closes cursor and
    returns pooled connection cleanly.
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=dictionary)
    try:
        conn.start_transaction()
        yield conn, cursor
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception as rb_exc:
            logger.warning("Failed to rollback transaction cleanly: %s", rb_exc)
        raise
    finally:
        try:
            cursor.close()
        finally:
            try:
                conn.close()
            except Exception as close_exc:
                logger.debug("Error closing transaction connection: %s", close_exc)


def _refresh_read_snapshot(conn):
    """End read-only transaction snapshot so subsequent reads see latest committed data."""
    try:
        conn.commit()
    except Exception as exc:
        logger.debug("Read snapshot refresh skipped: %s", exc)


def query_all(sql, params=None):
    """Run a read-only SELECT query and return all rows as dicts."""
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(sql, params or ())
        rows = cursor.fetchall()
        _refresh_read_snapshot(conn)
        return rows
    finally:
        cursor.close()


def query_one(sql, params=None):
    """Run a read-only SELECT query and return a single row as dict or None."""
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(sql, params or ())
        row = cursor.fetchone()
        _refresh_read_snapshot(conn)
        return row
    finally:
        cursor.close()


def serialize_row(row):
    """Convert Decimal, date, and datetime values in a row dict to JSON-safe types."""
    if row is None:
        return None
    serialized = {}
    for key, value in row.items():
        if isinstance(value, Decimal):
            serialized[key] = float(value)
        elif isinstance(value, datetime):
            serialized[key] = value.strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(value, date):
            serialized[key] = value.isoformat()
        else:
            serialized[key] = value
    return serialized


def serialize_rows(rows):
    """Serialize a list of row dicts for JSON responses."""
    return [serialize_row(r) for r in rows]
