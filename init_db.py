"""Helper script to initialize vehicle_rental_db schema and seed sample data in MySQL 8."""

from pathlib import Path
import mysql.connector
from config import Config


def run_sql_file(cursor, path):
    """Execute SQL statements from a file safely."""
    sql_text = Path(path).read_text(encoding="utf-8")
    for statement in [stmt.strip() for stmt in sql_text.split(";") if stmt.strip()]:
        cursor.execute(statement)


def main():
    base_dir = Path(__file__).resolve().parent
    schema_path = base_dir / "database" / "schema.sql"
    seed_path = base_dir / "database" / "seed.sql"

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
        cursor.execute(f"USE {Config.DB_NAME}")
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
