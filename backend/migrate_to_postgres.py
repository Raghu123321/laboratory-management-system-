"""
One-time migration script: copy local SQLite data (LapData/lap.db) into PostgreSQL (Supabase).

Usage:
    1. Set DATABASE_URL in your root `.env` file (or export it in your shell).
    2. Install psycopg2-binary:  pip install psycopg2-binary
    3. Run:  python backend/migrate_to_postgres.py

Safe to re-run: uses ON CONFLICT DO NOTHING and resets PostgreSQL ID sequences.
"""

import os
import sqlite3
import sys

# Ensure backend/ imports work regardless of current working directory
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from config import DATABASE_URL, DB_NAME
from models.database import getdb, is_postgres
from models.schema import init_database

# Tables in foreign-key dependency order
TABLES_IN_ORDER = [
    "patients",
    "doctors",
    "analysis_templates",
    "analysis_instances",
    "results",
    "lab_comments",
]


def _sqlite_columns(sqlite_cur, table):
    rows = sqlite_cur.execute(f'PRAGMA table_info("{table}")').fetchall()
    return [r[1] for r in rows]


def _pg_columns(pg_cur, table):
    pg_cur.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = ?
        """,
        (table,),
    )
    return {r[0] for r in pg_cur.fetchall()}


def _reset_sequence(pg_cur, table):
    pg_cur.execute(
        f"""
        SELECT setval(
            pg_get_serial_sequence('{table}', 'id'),
            COALESCE((SELECT MAX(id) FROM {table}), 1),
            (SELECT COUNT(*) > 0 FROM {table})
        )
        """
    )


def migrate(sqlite_path=None):
    source_path = sqlite_path or DB_NAME

    if not is_postgres():
        print("ERROR: DATABASE_URL is not set.")
        print("Add your Supabase Postgres URI to .env as DATABASE_URL=postgresql://...")
        sys.exit(1)

    if not os.path.isfile(source_path):
        print(f"ERROR: SQLite database not found at: {source_path}")
        sys.exit(1)

    print(f"Source SQLite DB : {source_path}")
    print("Target DB        : PostgreSQL (from DATABASE_URL)")

    # Ensure tables and columns exist in PostgreSQL
    init_database()

    src_conn = sqlite3.connect(source_path)
    src_cur = src_conn.cursor()

    dst_conn = getdb()
    dst_cur = dst_conn.cursor()

    try:
        for table in TABLES_IN_ORDER:
            src_cols = _sqlite_columns(src_cur, table)
            dst_cols = _pg_columns(dst_cur, table)
            cols = [c for c in src_cols if c in dst_cols]

            if not cols:
                print(f"  - {table}: skipped (no matching columns)")
                continue

            col_list = ", ".join(f'"{c}"' for c in cols)
            placeholders = ", ".join("?" for _ in cols)
            rows = src_cur.execute(f'SELECT {col_list} FROM "{table}"').fetchall()

            if rows:
                insert_sql = (
                    f'INSERT INTO "{table}" ({col_list}) '
                    f"VALUES ({placeholders}) ON CONFLICT DO NOTHING"
                )
                dst_cur.executemany(insert_sql, rows)

            _reset_sequence(dst_cur, table)
            dst_cur.execute(f'SELECT COUNT(*) FROM "{table}"')
            pg_total = dst_cur.fetchone()[0]
            print(f"  - {table}: source={len(rows)} rows -> postgres={pg_total} rows")

        dst_conn.commit()
        print("\nMigration completed successfully!")
        print("Note: Add the exact same DATABASE_URL in Render -> Environment Variables.")
    except Exception as exc:
        dst_conn.rollback()
        print(f"\nMigration FAILED (rolled back): {exc}")
        sys.exit(1)
    finally:
        src_conn.close()
        dst_conn.close()


if __name__ == "__main__":
    arg_path = sys.argv[1] if len(sys.argv) > 1 else None
    migrate(arg_path)
