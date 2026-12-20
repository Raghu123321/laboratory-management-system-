"""
Database connection layer supporting both:
- PostgreSQL (e.g. Supabase) when DATABASE_URL is set
- Local SQLite (LapData/lap.db) when DATABASE_URL is empty
"""

import re
import sqlite3
import threading
from urllib.parse import urlparse

from config import DATABASE_URL, DB_NAME

try:
    import psycopg2
    from psycopg2 import pool as pg_pool
except ImportError:
    psycopg2 = None
    pg_pool = None

_pool_lock = threading.Lock()
_pg_pool = None

_INSERT_OR_IGNORE_RE = re.compile(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\s+", re.IGNORECASE)


def is_postgres():
    """Return True when DATABASE_URL is configured for PostgreSQL."""
    return bool(DATABASE_URL)


def _normalize_pg_dsn(dsn):
    if dsn.startswith("postgres://"):
        dsn = "postgresql://" + dsn[len("postgres://"):]
    parsed = urlparse(dsn)
    host = (parsed.hostname or "").lower()
    if host not in ("", "localhost", "127.0.0.1") and "sslmode=" not in dsn:
        sep = "&" if "?" in dsn else "?"
        dsn = f"{dsn}{sep}sslmode=require"
    return dsn


def _get_pg_pool():
    global _pg_pool
    if psycopg2 is None:
        raise RuntimeError(
            "DATABASE_URL is set, but psycopg2 is not installed. "
            "Install it with: pip install psycopg2-binary"
        )
    if _pg_pool is None:
        with _pool_lock:
            if _pg_pool is None:
                dsn = _normalize_pg_dsn(DATABASE_URL)
                _pg_pool = pg_pool.ThreadedConnectionPool(1, 8, dsn=dsn)
    return _pg_pool


def _translate_sql(sql):
    """Translate SQLite `?` placeholders and `INSERT OR IGNORE` to PostgreSQL syntax."""
    text = sql
    insert_or_ignore = bool(_INSERT_OR_IGNORE_RE.match(text))
    if insert_or_ignore:
        text = _INSERT_OR_IGNORE_RE.sub("INSERT INTO ", text, count=1)

    # Replace `?` with `%s` only outside single-quoted string literals
    out = []
    in_quote = False
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "'":
            out.append(ch)
            if in_quote and i + 1 < n and text[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_quote = not in_quote
        elif ch == "?" and not in_quote:
            out.append("%s")
        elif ch == "%" and not in_quote:
            # Escape literal percent signs for psycopg2 formatting
            out.append("%%")
        else:
            out.append(ch)
        i += 1
    result = "".join(out)

    if insert_or_ignore and "ON CONFLICT" not in result.upper():
        stripped = result.rstrip()
        if stripped.endswith(";"):
            result = stripped[:-1] + " ON CONFLICT DO NOTHING;"
        else:
            result = stripped + " ON CONFLICT DO NOTHING"

    return result


class _PgCursor:
    def __init__(self, raw_cursor):
        self._cur = raw_cursor

    def execute(self, sql, params=None):
        translated = _translate_sql(sql)
        if params is None:
            return self._cur.execute(translated)
        return self._cur.execute(translated, params)

    def executemany(self, sql, seq_of_params):
        translated = _translate_sql(sql)
        return self._cur.executemany(translated, seq_of_params)

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    def fetchmany(self, size=None):
        return self._cur.fetchmany() if size is None else self._cur.fetchmany(size)

    def close(self):
        return self._cur.close()

    @property
    def rowcount(self):
        return self._cur.rowcount

    @property
    def description(self):
        return self._cur.description

    def __iter__(self):
        return iter(self._cur)

    def __getattr__(self, name):
        return getattr(self._cur, name)


class _PgConnection:
    def __init__(self, raw_conn, owner_pool):
        self._conn = raw_conn
        self._pool = owner_pool
        self._closed = False

    def cursor(self):
        return _PgCursor(self._conn.cursor())

    def execute(self, sql, params=None):
        cur = self.cursor()
        cur.execute(sql, params)
        return cur

    def commit(self):
        return self._conn.commit()

    def rollback(self):
        return self._conn.rollback()

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            if not self._conn.closed:
                # Reset any aborted/uncommitted transaction before returning to pool
                self._conn.rollback()
            self._pool.putconn(self._conn, close=bool(self._conn.closed))
        except Exception:
            try:
                self._pool.putconn(self._conn, close=True)
            except Exception:
                pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.rollback()
        self.close()


def insert_returning_id(cur, sql, params=()):
    """Insert a row and return its auto-generated primary key on both SQLite and PostgreSQL."""
    if is_postgres():
        stmt = sql.rstrip().rstrip(";") + " RETURNING id"
        cur.execute(stmt, params)
        return cur.fetchone()[0]
    cur.execute(sql, params)
    return cur.lastrowid


def getdb():
    """Open a connection to PostgreSQL (if DATABASE_URL is set) or SQLite."""
    if is_postgres():
        pool = _get_pg_pool()
        raw_conn = pool.getconn()
        # Handle stale/dropped pooled connections cleanly
        if raw_conn.closed:
            pool.putconn(raw_conn, close=True)
            raw_conn = pool.getconn()
        return _PgConnection(raw_conn, pool)

    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
