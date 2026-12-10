"""Helper script to initialize vehicle_rental_db schema and seed sample data in MySQL 8."""

from pathlib import Path
import re
import mysql.connector
from config import Config

DB_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


def split_sql_statements(sql_text):
    """Strip SQL line comments and split into executable statements."""
    cleaned_lines = [
        line for line in sql_text.splitlines() if not line.lstrip().startswith("--")
    ]
    cleaned = "\n".join(cleaned_lines)
    return [stmt.strip() for stmt in cleaned.split(";") if stmt.strip()]


def run_sql_file(cursor, path):
    """Execute SQL statements from a file safely."""
    sql_text = Path(path).read_text(encoding="utf-8")
    for statement in split_sql_statements(sql_text):
        cursor.execute(statement)


def main():
    base_dir = Path(__file__).resolve().parent
    schema_path = base_dir / "database" / "schema.sql"
    seed_path = base_dir / "database" / "seed.sql"

    if not DB_NAME_RE.match(Config.DB_NAME or ""):
        raise ValueError(f"Unsafe DB_NAME identifier: {Config.DB_NAME!r}")

    conn = mysql.connector.connect(
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        charset="utf8mb4",
        collation="utf8mb4_unicode_ci",
        autocommit=True,
    )
    cursor = conn.cursor()
    try:
        print("Applying database/schema.sql...")
        run_sql_file(cursor, schema_path)
        cursor.execute(f"USE `{Config.DB_NAME}`")
        cursor.execute("SELECT COUNT(*) FROM users")
        user_count = cursor.fetchone()[0]
        if user_count == 0:
            print("Seeding sample data from database/seed.sql...")
            run_sql_file(cursor, seed_path)
            print("Database initialized and seeded successfully.")
        else:
            print(f"Database already contains {user_count} user(s); skipping seed.sql.")
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
