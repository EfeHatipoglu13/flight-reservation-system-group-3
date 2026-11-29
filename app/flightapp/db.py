"""Database access helpers (PostgreSQL through psycopg2).

One connection is opened per HTTP request and closed automatically at the
end of the request. Every SQL statement uses %s placeholders, so user input
is always sent as a parameter and never concatenated into the SQL text
(this prevents SQL injection).
"""
from contextlib import contextmanager

import psycopg2
import psycopg2.extras
from flask import current_app, g

# PostgreSQL error codes (SQLSTATE) we handle in the application
UNIQUE_VIOLATION = "23505"
FOREIGN_KEY_VIOLATION = "23503"
CHECK_VIOLATION = "23514"
NOT_NULL_VIOLATION = "23502"


def get_db():
    """Return the connection of the current request (opened on first use)."""
    if "db" not in g:
        g.db = psycopg2.connect(current_app.config["DATABASE_URL"],
                                cursor_factory=psycopg2.extras.RealDictCursor)
    return g.db


def close_db(exception=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_app(app):
    app.teardown_appcontext(close_db)


def query(sql, params=(), one=False):
    """Run a SELECT statement and return a list of rows (dicts) or one row."""
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    except psycopg2.Error:
        conn.rollback()
        raise
    if one:
        return rows[0] if rows else None
    return rows


@contextmanager
def transaction():
    """Run several statements as ONE transaction.

        with transaction() as cur:
            cur.execute(...)
            cur.execute(...)

    COMMIT if the block finishes, ROLLBACK if any statement fails.
    """
    conn = get_db()
    try:
        with conn.cursor() as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def execute(sql, params=(), returning=False):
    """Run one INSERT / UPDATE / DELETE in its own transaction.

    Returns the first row when the statement has a RETURNING clause,
    otherwise the number of affected rows.
    """
    with transaction() as cur:
        cur.execute(sql, params)
        return cur.fetchone() if returning else cur.rowcount


def error_message(exc, messages=None):
    """Translate a database error into a short message for the user.

    `messages` maps constraint names (as written in 01_schema.sql) to text.
    """
    diag = getattr(exc, "diag", None)
    constraint = getattr(diag, "constraint_name", None)
    if messages and constraint in messages:
        return messages[constraint]
    if exc.pgcode == FOREIGN_KEY_VIOLATION:
        return "This record is used by other records, so it cannot be deleted or changed."
    if exc.pgcode == UNIQUE_VIOLATION:
        return "A record with the same unique value already exists."
    primary = getattr(diag, "message_primary", None)
    return f"The database rejected the data: {primary or 'invalid value'}."
