"""PostgreSQL data access layer and idempotent initialization for UMBB Portal."""

from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from app.config import CATEGORIES, DB_DIR, get_settings

logger = logging.getLogger(__name__)

# Deterministic advisory lock key ("UMBB" ASCII bytes) preventing concurrent seed races.
_INIT_LOCK_KEY = 0x554D4242

_ANNOUNCEMENT_SELECT = """
SELECT
    a.id,
    a.title,
    a.summary,
    a.body,
    a.category,
    a.department_id,
    d.name AS department_name,
    d.slug AS department_slug,
    d.code AS department_code,
    a.author,
    a.is_pinned,
    a.created_at,
    a.updated_at
FROM announcements a
LEFT JOIN departments d ON d.id = a.department_id
"""


@contextmanager
def get_connection(database_url: str | None = None) -> Iterator[psycopg.Connection[dict[str, Any]]]:
    """Open a short-lived PostgreSQL connection returning dict rows."""
    dsn = database_url or get_settings().database_url
    conn = psycopg.connect(dsn, row_factory=dict_row, connect_timeout=5)
    try:
        yield conn
    finally:
        conn.close()


def init_db(
    *,
    max_retries: int | None = None,
    retry_delay: float | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    """Apply idempotent schema and seed initial data ONLY when departments table is empty."""
    settings = get_settings()
    dsn = database_url or settings.database_url
    attempts = max_retries if max_retries is not None else settings.db_init_max_retries
    delay = retry_delay if retry_delay is not None else settings.db_init_retry_delay

    schema_sql = (DB_DIR / "schema.sql").read_text(encoding="utf-8")
    seed_sql = (DB_DIR / "seed.sql").read_text(encoding="utf-8")

    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            with get_connection(dsn) as conn:
                with conn.transaction():
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (_INIT_LOCK_KEY,))
                    conn.execute(schema_sql)
                    row = conn.execute("SELECT COUNT(*) AS count FROM departments").fetchone()
                    dept_count = int(row["count"]) if row else 0
                    seeded = False
                    if dept_count == 0:
                        conn.execute(seed_sql)
                        seeded = True
                        row = conn.execute("SELECT COUNT(*) AS count FROM departments").fetchone()
                        dept_count = int(row["count"]) if row else 0
                        logger.info("Database seeded with %d initial UMBB departments.", dept_count)
                    else:
                        logger.info(
                            "Database already initialized (%d departments present); skipping seed.",
                            dept_count,
                        )
                    return {"seeded": seeded, "department_count": dept_count}
        except (psycopg.Error, OSError) as exc:
            last_error = exc
            if attempt < attempts:
                logger.warning(
                    "Database init attempt %d/%d failed (%s); retrying in %.1fs...",
                    attempt,
                    attempts,
                    exc,
                    delay,
                )
                time.sleep(delay)
            else:
                logger.error("Database initialization failed after %d attempts: %s", attempts, exc)

    assert last_error is not None
    raise last_error


def check_db_health() -> tuple[bool, float, str | None]:
    """Execute SELECT 1 against PostgreSQL and return (ok, latency_ms, error)."""
    start = time.perf_counter()
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1").fetchone()
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return True, latency_ms, None
    except (psycopg.Error, OSError) as exc:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return False, latency_ms, str(exc)


def list_departments() -> list[dict[str, Any]]:
    """Return all departments with live announcement counts."""
    query = """
    SELECT
        d.id,
        d.code,
        d.name,
        d.slug,
        d.head_name,
        d.building,
        d.email,
        d.description,
        COUNT(a.id)::INT AS announcement_count,
        d.created_at
    FROM departments d
    LEFT JOIN announcements a ON a.department_id = d.id
    GROUP BY d.id
    ORDER BY d.name ASC
    """
    with get_connection() as conn:
        return list(conn.execute(query).fetchall())


def get_department_by_slug(slug: str) -> dict[str, Any] | None:
    """Return a single department matching slug, or None."""
    query = """
    SELECT
        d.id,
        d.code,
        d.name,
        d.slug,
        d.head_name,
        d.building,
        d.email,
        d.description,
        COUNT(a.id)::INT AS announcement_count,
        d.created_at
    FROM departments d
    LEFT JOIN announcements a ON a.department_id = d.id
    WHERE d.slug = %s
    GROUP BY d.id
    """
    with get_connection() as conn:
        return conn.execute(query, (slug,)).fetchone()


def get_department_by_id(department_id: int) -> dict[str, Any] | None:
    """Return a single department matching primary key id, or None."""
    query = """
    SELECT
        d.id,
        d.code,
        d.name,
        d.slug,
        d.head_name,
        d.building,
        d.email,
        d.description,
        COUNT(a.id)::INT AS announcement_count,
        d.created_at
    FROM departments d
    LEFT JOIN announcements a ON a.department_id = d.id
    WHERE d.id = %s
    GROUP BY d.id
    """
    with get_connection() as conn:
        return conn.execute(query, (department_id,)).fetchone()


def list_announcements(
    *,
    q: str | None = None,
    department_slug: str | None = None,
    category: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """List announcements with optional full-text-like search, department slug, and category filters."""
    clauses: list[str] = []
    params: list[Any] = []

    q_clean = (q or "").strip()
    if q_clean:
        pattern = f"%{q_clean}%"
        clauses.append(
            "(a.title ILIKE %s OR a.summary ILIKE %s OR a.body ILIKE %s "
            "OR a.author ILIKE %s OR COALESCE(d.name, '') ILIKE %s)"
        )
        params.extend([pattern, pattern, pattern, pattern, pattern])

    dept_clean = (department_slug or "").strip()
    if dept_clean:
        if dept_clean == "university-wide":
            clauses.append("a.department_id IS NULL")
        else:
            clauses.append("d.slug = %s")
            params.append(dept_clean)

    cat_clean = (category or "").strip()
    if cat_clean:
        clauses.append("a.category = %s")
        params.append(cat_clean)

    query = _ANNOUNCEMENT_SELECT
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY a.is_pinned DESC, a.created_at DESC, a.id DESC"

    if limit is not None:
        query += " LIMIT %s"
        params.append(limit)

    with get_connection() as conn:
        return list(conn.execute(query, params).fetchall())


def get_announcement(announcement_id: int) -> dict[str, Any] | None:
    """Return a single announcement joined with department metadata, or None."""
    query = _ANNOUNCEMENT_SELECT + " WHERE a.id = %s"
    with get_connection() as conn:
        return conn.execute(query, (announcement_id,)).fetchone()


def list_related_announcements(
    announcement_id: int,
    department_id: int | None,
    category: str,
    *,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Return up to `limit` related announcements, prioritizing same department and category."""
    query = (
        _ANNOUNCEMENT_SELECT
        + """
        WHERE a.id <> %s
        ORDER BY
            CASE WHEN a.department_id = %s THEN 1 ELSE 0 END DESC,
            CASE WHEN a.category = %s THEN 1 ELSE 0 END DESC,
            a.is_pinned DESC,
            a.created_at DESC,
            a.id DESC
        LIMIT %s
        """
    )
    params = (announcement_id, department_id, category, limit)
    with get_connection() as conn:
        return list(conn.execute(query, params).fetchall())


def create_announcement(
    *,
    title: str,
    summary: str,
    body: str,
    category: str,
    department_id: int | None,
    author: str,
    is_pinned: bool,
) -> dict[str, Any]:
    """Insert a new announcement and return the created record with department details."""
    insert_sql = """
    INSERT INTO announcements (
        title, summary, body, category, department_id, author, is_pinned
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    RETURNING id
    """
    with get_connection() as conn:
        with conn.transaction():
            created_row = conn.execute(
                insert_sql,
                (title, summary, body, category, department_id, author, is_pinned),
            ).fetchone()
            assert created_row is not None
            new_id = int(created_row["id"])
            full_row = conn.execute(
                _ANNOUNCEMENT_SELECT + " WHERE a.id = %s",
                (new_id,),
            ).fetchone()
            assert full_row is not None
            return dict(full_row)


def update_announcement(
    announcement_id: int,
    *,
    title: str,
    summary: str,
    body: str,
    category: str,
    department_id: int | None,
    author: str,
    is_pinned: bool,
) -> dict[str, Any] | None:
    """Update an existing announcement and return the updated record, or None if not found."""
    update_sql = """
    UPDATE announcements
    SET
        title = %s,
        summary = %s,
        body = %s,
        category = %s,
        department_id = %s,
        author = %s,
        is_pinned = %s,
        updated_at = NOW()
    WHERE id = %s
    RETURNING id
    """
    with get_connection() as conn:
        with conn.transaction():
            updated_row = conn.execute(
                update_sql,
                (
                    title,
                    summary,
                    body,
                    category,
                    department_id,
                    author,
                    is_pinned,
                    announcement_id,
                ),
            ).fetchone()
            if updated_row is None:
                return None
            full_row = conn.execute(
                _ANNOUNCEMENT_SELECT + " WHERE a.id = %s",
                (announcement_id,),
            ).fetchone()
            return dict(full_row) if full_row is not None else None


def delete_announcement(announcement_id: int) -> dict[str, Any] | None:
    """Delete an announcement by id and return its id/title if deleted, or None."""
    delete_sql = "DELETE FROM announcements WHERE id = %s RETURNING id, title"
    with get_connection() as conn:
        with conn.transaction():
            deleted = conn.execute(delete_sql, (announcement_id,)).fetchone()
            return dict(deleted) if deleted is not None else None


def get_stats() -> dict[str, Any]:
    """Return aggregate counts for the home page and admin dashboard."""
    with get_connection() as conn:
        dept_row = conn.execute("SELECT COUNT(*)::INT AS count FROM departments").fetchone()
        ann_row = conn.execute(
            """
            SELECT
                COUNT(*)::INT AS total_count,
                COALESCE(SUM(CASE WHEN is_pinned THEN 1 ELSE 0 END), 0)::INT AS pinned_count
            FROM announcements
            """
        ).fetchone()
        cat_rows = conn.execute(
            """
            SELECT category, COUNT(*)::INT AS count
            FROM announcements
            GROUP BY category
            """
        ).fetchall()

    category_counts: dict[str, int] = {cat: 0 for cat in CATEGORIES}
    for row in cat_rows:
        cat_name = str(row["category"])
        category_counts[cat_name] = int(row["count"])

    return {
        "department_count": int(dept_row["count"]) if dept_row else 0,
        "announcement_count": int(ann_row["total_count"]) if ann_row else 0,
        "pinned_count": int(ann_row["pinned_count"]) if ann_row else 0,
        "category_counts": category_counts,
    }
