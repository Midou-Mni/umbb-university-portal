"""Automated tests for the UMBB Information & Announcement Portal backend, database, auth, templates, and routes."""

from __future__ import annotations

import base64
import html
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pytest
from fastapi.testclient import TestClient

from app import database
from app.auth import (
    create_session_token,
    sanitize_next_url,
    verify_credentials,
)
from app.config import (
    CATEGORIES,
    DB_DIR,
    FLASH_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    STATIC_DIR,
    TEMPLATES_DIR,
    build_database_url_from_env,
    normalize_database_url,
)
from app.main import app

TEMPLATES_PRESENT = all(
    (TEMPLATES_DIR / name).is_file()
    for name in (
        "base.html",
        "home.html",
        "departments.html",
        "announcements.html",
        "announcement_detail.html",
        "admin_login.html",
        "admin_dashboard.html",
        "admin_form.html",
    )
)

ADMIN_USER = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASS = os.getenv("ADMIN_PASSWORD", "umbb-admin-2026")


def _basic_auth_header(username: str, password: str) -> dict[str, str]:
    token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
    return {"Authorization": f"Basic {token}"}


@pytest.fixture()
def pg_db() -> Iterator[None]:
    """Reset and idempotently initialize the live PostgreSQL schema before a DB test."""
    with database.get_connection() as conn:
        with conn.transaction():
            conn.execute("DROP TABLE IF EXISTS announcements CASCADE;")
            conn.execute("DROP TABLE IF EXISTS departments CASCADE;")
    database.init_db(max_retries=3, retry_delay=0.2)
    yield


@pytest.fixture()
def client(pg_db: None) -> Iterator[TestClient]:
    """Provide a FastAPI TestClient running full lifespan against live PostgreSQL."""
    with TestClient(app) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# Pure Unit Tests (No External PostgreSQL Daemon Required)
# ---------------------------------------------------------------------------


def test_normalize_database_url_and_env_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    assert (
        normalize_database_url("postgres://u:p@host:5432/db")
        == "postgresql://u:p@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql://u:p@host:5432/db")
        == "postgresql://u:p@host:5432/db"
    )

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_HOST", "db")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_NAME", "umbb_portal")
    monkeypatch.setenv("DB_USER", "umbb_user")
    monkeypatch.setenv("DB_PASSWORD", "s@fe/pass")
    assert (
        build_database_url_from_env()
        == "postgresql://umbb_user:s%40fe%2Fpass@db:5432/umbb_portal"
    )

    # Verify default fallback values match UMBB config
    for key in ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"):
        monkeypatch.delenv(key, raising=False)
    assert build_database_url_from_env() == "postgresql://umbb_user:umbb_pass@localhost:5432/umbb_portal"


def test_sanitize_next_url_prevents_open_redirects() -> None:
    assert sanitize_next_url("/admin") == "/admin"
    assert sanitize_next_url("/admin/announcements/new") == "/admin/announcements/new"
    assert sanitize_next_url("https://evil.example/phish") == "/admin"
    assert sanitize_next_url("//evil.example/phish") == "/admin"
    assert sanitize_next_url("/admin\r\nSet-Cookie: bad=1") == "/admin"
    assert sanitize_next_url("") == "/admin"


def test_verify_credentials_and_session_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_USERNAME", "umbb_admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "secret-pass-2026")
    monkeypatch.setenv("SESSION_SECRET", "unit-test-secret-key")

    assert verify_credentials("umbb_admin", "secret-pass-2026") is True
    assert verify_credentials("umbb_admin", "wrong") is False
    assert verify_credentials("other", "secret-pass-2026") is False

    token = create_session_token("umbb_admin")
    assert isinstance(token, str) and "." in token


def test_sql_schema_and_seed_integrity() -> None:
    schema_sql = (DB_DIR / "schema.sql").read_text(encoding="utf-8")
    seed_sql = (DB_DIR / "seed.sql").read_text(encoding="utf-8")

    assert "CREATE TABLE IF NOT EXISTS departments" in schema_sql
    assert "CREATE TABLE IF NOT EXISTS announcements" in schema_sql
    assert "ON DELETE SET NULL" in schema_sql
    for cat in CATEGORIES:
        assert f"'{cat}'" in schema_sql
        assert f"'{cat}'" in seed_sql

    # Verify UMBB branding in seed data
    assert "UMBB" in seed_sql
    assert "@umbb-demo.dz" in seed_sql

    # Verify 6 departments and 8 announcements (2 pinned) are seeded
    for code in ("'INFO'", "'MATH'", "'ELEC'", "'PHYS'", "'CHEM'", "'ECON'"):
        assert code in seed_sql
    assert seed_sql.count("TRUE,") == 2
    assert seed_sql.count("FALSE,") == 6


@pytest.mark.skipif(not TEMPLATES_PRESENT, reason="Frontend templates not yet present")
def test_routes_and_all_templates_render_with_mock_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise every FastAPI route, auth flow, universal flash toast, static asset, and Jinja2 template."""
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
    departments: list[dict[str, Any]] = [
        {
            "id": 1,
            "code": "INFO",
            "name": "Computer Science",
            "slug": "computer-science",
            "head_name": "Prof. Karim Boudiaf",
            "building": "Faculty of Sciences, Block B",
            "email": "info@umbb-demo.dz",
            "description": "Software engineering, cloud computing, and distributed systems.",
            "announcement_count": 1,
            "created_at": now,
        }
    ]
    announcements: list[dict[str, Any]] = [
        {
            "id": 1,
            "title": "UMBB Cloud Computing & Distributed Systems Student Demo Day 2026",
            "summary": "Master 1 Computer Science teams present live cloud deployments.",
            "body": "Paragraph one.\n\nParagraph two.",
            "category": "Event",
            "department_id": 1,
            "department_name": "Computer Science",
            "department_slug": "computer-science",
            "department_code": "INFO",
            "author": "Prof. Karim Boudiaf",
            "is_pinned": True,
            "created_at": now,
            "updated_at": now,
        },
        {
            "id": 2,
            "title": "Spring Registration Calendar",
            "summary": "University-wide registration schedule.",
            "body": "Registration opens Monday.",
            "category": "Academic",
            "department_id": None,
            "department_name": None,
            "department_slug": None,
            "department_code": None,
            "author": "Office of Academic Affairs",
            "is_pinned": False,
            "created_at": now,
            "updated_at": now,
        },
    ]

    def _list_announcements(
        *,
        q: str | None = None,
        department_slug: str | None = None,
        category: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        items = list(announcements)
        if q:
            ql = q.lower()
            items = [i for i in items if ql in i["title"].lower() or ql in i["summary"].lower()]
        if department_slug:
            items = [i for i in items if i["department_slug"] == department_slug]
        if category:
            items = [i for i in items if i["category"] == category]
        return items[:limit] if limit else items

    def _get_announcement(aid: int) -> dict[str, Any] | None:
        return next((i for i in announcements if i["id"] == aid), None)

    def _create_announcement(**kwargs: Any) -> dict[str, Any]:
        new_id = max((i["id"] for i in announcements), default=0) + 1
        dept = next((d for d in departments if d["id"] == kwargs["department_id"]), None)
        rec = {
            "id": new_id,
            **kwargs,
            "department_name": dept["name"] if dept else None,
            "department_slug": dept["slug"] if dept else None,
            "department_code": dept["code"] if dept else None,
            "created_at": now,
            "updated_at": now,
        }
        announcements.append(rec)
        return rec

    def _update_announcement(aid: int, **kwargs: Any) -> dict[str, Any] | None:
        rec = _get_announcement(aid)
        if rec is None:
            return None
        dept = next((d for d in departments if d["id"] == kwargs["department_id"]), None)
        rec.update(
            **kwargs,
            department_name=dept["name"] if dept else None,
            department_slug=dept["slug"] if dept else None,
            department_code=dept["code"] if dept else None,
            updated_at=now,
        )
        return rec

    def _delete_announcement(aid: int) -> dict[str, Any] | None:
        rec = _get_announcement(aid)
        if rec is None:
            return None
        announcements.remove(rec)
        return {"id": rec["id"], "title": rec["title"]}

    monkeypatch.setattr(database, "init_db", lambda **_kw: {"seeded": False, "department_count": 1})
    monkeypatch.setattr(database, "check_db_health", lambda: (True, 0.42, None))
    monkeypatch.setattr(database, "list_departments", lambda: list(departments))
    monkeypatch.setattr(
        database,
        "get_department_by_id",
        lambda did: next((d for d in departments if d["id"] == did), None),
    )
    monkeypatch.setattr(database, "list_announcements", _list_announcements)
    monkeypatch.setattr(database, "get_announcement", _get_announcement)
    monkeypatch.setattr(
        database,
        "list_related_announcements",
        lambda aid, _did, _cat, limit=3: [i for i in announcements if i["id"] != aid][:limit],
    )
    monkeypatch.setattr(database, "create_announcement", _create_announcement)
    monkeypatch.setattr(database, "update_announcement", _update_announcement)
    monkeypatch.setattr(database, "delete_announcement", _delete_announcement)
    monkeypatch.setattr(
        database,
        "get_stats",
        lambda: {
            "department_count": len(departments),
            "announcement_count": len(announcements),
            "pinned_count": sum(1 for i in announcements if i["is_pinned"]),
            "category_counts": {c: sum(1 for i in announcements if i["category"] == c) for c in CATEGORIES},
        },
    )

    with TestClient(app) as mock_client:
        # Static assets
        for static_path in ("/static/css/styles.css", "/static/js/app.js", "/static/img/crest.svg"):
            if (STATIC_DIR / static_path.removeprefix("/static/")).is_file():
                assert mock_client.get(static_path).status_code == 200

        # Public HTML pages & health
        assert mock_client.get("/health").json()["status"] == "ok"
        assert "Student Demo Day 2026" in mock_client.get("/").text
        assert "Computer Science" in mock_client.get("/departments").text
        assert "Student Demo Day 2026" in mock_client.get("/announcements?category=Event").text
        assert "Paragraph two." in mock_client.get("/announcements/1").text
        assert mock_client.get("/announcements/999").status_code == 404

        # Unauthenticated admin redirect emits info flash toast + API returns 401
        redir = mock_client.get("/admin", follow_redirects=False)
        assert redir.status_code == 303
        assert FLASH_COOKIE_NAME in redir.cookies
        login_after_redir = mock_client.get("/admin", follow_redirects=True)
        assert login_after_redir.status_code == 200
        assert "Please sign in to access the admin area." in login_after_redir.text
        assert mock_client.post("/api/announcements", json={"title": "x", "body": "y"}).status_code == 401

        # Failed login renders inline error AND error toast
        bad = mock_client.post(
            "/admin/login",
            data={"username": ADMIN_USER, "password": "wrong", "next": "/admin"},
        )
        assert bad.status_code == 401
        assert "Invalid username or password." in bad.text

        # Valid login emits success flash toast
        dash = mock_client.post(
            "/admin/login",
            data={"username": ADMIN_USER, "password": ADMIN_PASS, "next": "/admin"},
            follow_redirects=True,
        )
        assert dash.status_code == 200
        assert f"Welcome back, {ADMIN_USER}." in dash.text
        assert "Student Demo Day 2026" in dash.text

        # Admin create/edit forms + validation error toast + create/edit/not-found/delete toasts
        assert mock_client.get("/admin/announcements/new").status_code == 200
        assert mock_client.get("/admin/announcements/1/edit").status_code == 200
        bad_form = mock_client.post(
            "/admin/announcements/new",
            data={"title": "", "summary": "S", "body": "B", "category": "Academic", "author": "A"},
        )
        assert bad_form.status_code == 400
        assert "Title is required." in bad_form.text

        created_page = mock_client.post(
            "/admin/announcements/new",
            data={
                "title": "New Mock Notice",
                "summary": "Summary",
                "body": "Body",
                "category": "Research",
                "department_id": "1",
                "author": "Admin",
                "is_pinned": "true",
            },
            follow_redirects=True,
        )
        assert created_page.status_code == 200
        assert "Announcement published." in created_page.text
        assert "New Mock Notice" in created_page.text

        edited_page = mock_client.post(
            "/admin/announcements/3/edit",
            data={
                "title": "Updated Mock Notice",
                "summary": "Updated summary",
                "body": "Updated body",
                "category": "Academic",
                "department_id": "",
                "author": "Admin",
            },
            follow_redirects=True,
        )
        assert edited_page.status_code == 200
        assert "Announcement updated." in edited_page.text
        assert "Updated Mock Notice" in edited_page.text

        # Missing announcement redirects to /admin with error toast
        missing_edit = mock_client.get("/admin/announcements/999/edit", follow_redirects=True)
        assert missing_edit.status_code == 200
        assert "Announcement not found." in missing_edit.text

        missing_delete = mock_client.post("/admin/announcements/999/delete", follow_redirects=True)
        assert missing_delete.status_code == 200
        assert "Announcement not found." in missing_delete.text

        deleted_page = mock_client.post("/admin/announcements/3/delete", follow_redirects=True)
        assert deleted_page.status_code == 200
        assert "Announcement deleted." in deleted_page.text

        # Logout emits info flash toast
        logout_page = mock_client.post("/admin/logout", follow_redirects=True)
        assert logout_page.status_code == 200
        assert "You have been signed out." in logout_page.text


# ---------------------------------------------------------------------------
# Live PostgreSQL Integration Tests
# ---------------------------------------------------------------------------


def test_pg_idempotent_init_db_preserves_modifications(pg_db: None) -> None:
    departments = database.list_departments()
    announcements = database.list_announcements()
    assert len(departments) == 6
    assert len(announcements) == 8
    assert sum(1 for item in announcements if item["is_pinned"]) == 2
    assert set(item["category"] for item in announcements) == set(CATEGORIES)

    # Modify an announcement and add a new one, simulating live admin activity
    first = announcements[0]
    database.update_announcement(
        first["id"],
        title="Edited Title Must Survive Restart",
        summary=first["summary"],
        body=first["body"],
        category=first["category"],
        department_id=first["department_id"],
        author=first["author"],
        is_pinned=first["is_pinned"],
    )
    created = database.create_announcement(
        title="Container Restart Persistence Record",
        summary="Verifies init_db never overwrites persisted rows.",
        body="Persisted across simulated application restart.",
        category="Administrative",
        department_id=departments[0]["id"],
        author="Admin Tester",
        is_pinned=False,
    )

    # Simulate container restart calling init_db() again
    result = database.init_db(max_retries=2, retry_delay=0.1)
    assert result["seeded"] is False
    assert result["department_count"] == 6

    after_announcements = database.list_announcements()
    assert len(after_announcements) == 9
    assert database.get_announcement(first["id"])["title"] == "Edited Title Must Survive Restart"
    assert database.get_announcement(created["id"]) is not None


def test_pg_health_endpoint_ok_and_degraded(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "connected"
    assert isinstance(payload["environment"], str) and payload["environment"]
    assert isinstance(payload["latency_ms"], (int, float))

    # Simulate unreachable database
    monkeypatch.setenv("DATABASE_URL", "postgresql://bad:bad@127.0.0.1:1/nonexistent")
    degraded = client.get("/health")
    assert degraded.status_code == 503
    degraded_payload = degraded.json()
    assert degraded_payload["status"] == "degraded"
    assert degraded_payload["database"] == "disconnected"


def test_pg_api_public_reads_and_filtering(client: TestClient) -> None:
    dept_resp = client.get("/api/departments")
    assert dept_resp.status_code == 200
    departments = dept_resp.json()
    assert len(departments) == 6
    expected_dept_keys = {
        "id",
        "code",
        "name",
        "slug",
        "head_name",
        "building",
        "email",
        "description",
        "announcement_count",
        "created_at",
    }
    assert expected_dept_keys.issubset(departments[0].keys())

    ann_resp = client.get("/api/announcements")
    assert ann_resp.status_code == 200
    announcements = ann_resp.json()
    assert len(announcements) == 8
    expected_ann_keys = {
        "id",
        "title",
        "summary",
        "body",
        "category",
        "department_id",
        "department_name",
        "department_slug",
        "department_code",
        "author",
        "is_pinned",
        "created_at",
        "updated_at",
    }
    assert expected_ann_keys.issubset(announcements[0].keys())
    # Pinned announcements appear first
    assert announcements[0]["is_pinned"] is True
    assert announcements[1]["is_pinned"] is True
    assert announcements[2]["is_pinned"] is False

    # Filter by category
    res_research = client.get("/api/announcements", params={"category": "Research"})
    assert res_research.status_code == 200
    research_items = res_research.json()
    assert len(research_items) >= 2
    assert all(item["category"] == "Research" for item in research_items)

    # Filter by department slug
    res_info = client.get(
        "/api/announcements",
        params={"department": "computer-science"},
    )
    assert res_info.status_code == 200
    info_items = res_info.json()
    assert len(info_items) == 1
    assert info_items[0]["department_code"] == "INFO"

    # Search query + SQL injection payload safety
    res_q = client.get("/api/announcements", params={"q": "Demo Day"})
    assert res_q.status_code == 200
    assert any("Demo Day" in item["title"] for item in res_q.json())

    res_sqli = client.get(
        "/api/announcements",
        params={"q": "' OR 1=1; DROP TABLE announcements; --"},
    )
    assert res_sqli.status_code == 200
    assert res_sqli.json() == []
    assert len(database.list_announcements()) == 8

    # Single announcement detail & 404
    first_id = announcements[0]["id"]
    detail = client.get(f"/api/announcements/{first_id}")
    assert detail.status_code == 200
    assert detail.json()["id"] == first_id
    assert client.get("/api/announcements/999999").status_code == 404


def test_pg_unauthenticated_requests_rejected(client: TestClient) -> None:
    sample_payload = {
        "title": "Unauthorized Post",
        "summary": "Should not be stored.",
        "body": "Rejected by auth middleware.",
        "category": "Academic",
        "author": "Intruder",
    }

    # API write endpoints require auth -> 401 + WWW-Authenticate: Basic
    post_resp = client.post("/api/announcements", json=sample_payload)
    assert post_resp.status_code == 401
    assert post_resp.headers.get("www-authenticate", "").startswith("Basic")

    first_id = database.list_announcements()[0]["id"]
    put_resp = client.put(f"/api/announcements/{first_id}", json={"title": "Hacked"})
    assert put_resp.status_code == 401

    del_resp = client.delete(f"/api/announcements/{first_id}")
    assert del_resp.status_code == 401

    # Wrong Basic Auth credentials -> 401
    bad_auth = client.post(
        "/api/announcements",
        json=sample_payload,
        headers=_basic_auth_header(ADMIN_USER, "wrong-password"),
    )
    assert bad_auth.status_code == 401

    # Malformed Authorization header -> 401 (never 500)
    malformed_auth = client.post(
        "/api/announcements",
        json=sample_payload,
        headers={"Authorization": "Basic !!!not-base64!!!"},
    )
    assert malformed_auth.status_code == 401

    # Admin HTML endpoints redirect to login (303) with flash cookie
    for method, path in (
        ("GET", "/admin"),
        ("GET", "/admin/announcements/new"),
        ("POST", "/admin/announcements/new"),
        ("GET", f"/admin/announcements/{first_id}/edit"),
        ("POST", f"/admin/announcements/{first_id}/edit"),
        ("POST", f"/admin/announcements/{first_id}/delete"),
    ):
        resp = client.request(method, path, follow_redirects=False)
        assert resp.status_code in (302, 303)
        assert resp.headers["location"].startswith("/admin/login?next=")
        assert FLASH_COOKIE_NAME in resp.cookies

    # Tampered session cookie is rejected
    client.cookies.set(SESSION_COOKIE_NAME, "tampered.invalid.token")
    tampered_resp = client.get("/admin", follow_redirects=False)
    assert tampered_resp.status_code == 303
    assert tampered_resp.headers["location"].startswith("/admin/login")


def test_pg_api_crud_with_http_basic_auth(client: TestClient) -> None:
    headers = _basic_auth_header(ADMIN_USER, ADMIN_PASS)
    dept_id = database.list_departments()[0]["id"]

    # Create
    create_resp = client.post(
        "/api/announcements",
        headers=headers,
        json={
            "title": "Docker Volume Persistence Verified",
            "summary": "Automated API creation test announcement.",
            "body": "Full body confirming PostgreSQL persistence over HTTP Basic Auth.",
            "category": "Research",
            "department_id": dept_id,
            "author": "Cloud Lab Admin",
            "is_pinned": True,
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    ann_id = created["id"]
    assert created["title"] == "Docker Volume Persistence Verified"
    assert created["department_id"] == dept_id
    assert created["department_name"] is not None
    assert created["is_pinned"] is True

    # Invalid department_id -> 400
    bad_dept_resp = client.post(
        "/api/announcements",
        headers=headers,
        json={
            "title": "Invalid Dept",
            "summary": "Testing invalid FK.",
            "body": "Body.",
            "category": "Academic",
            "department_id": 999999,
            "author": "Admin",
        },
    )
    assert bad_dept_resp.status_code == 400

    # Update (including clearing department_id to null for university-wide)
    update_resp = client.put(
        f"/api/announcements/{ann_id}",
        headers=headers,
        json={
            "title": "Docker Volume Persistence Updated",
            "category": "Administrative",
            "department_id": None,
            "is_pinned": False,
        },
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["title"] == "Docker Volume Persistence Updated"
    assert updated["category"] == "Administrative"
    assert updated["department_id"] is None
    assert updated["department_name"] is None
    assert updated["is_pinned"] is False

    # Verify persisted directly in PostgreSQL
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT title, category, department_id FROM announcements WHERE id = %s",
            (ann_id,),
        ).fetchone()
        assert row is not None
        assert row["title"] == "Docker Volume Persistence Updated"
        assert row["category"] == "Administrative"
        assert row["department_id"] is None

    # Delete
    delete_resp = client.delete(f"/api/announcements/{ann_id}", headers=headers)
    assert delete_resp.status_code == 200
    assert delete_resp.json() == {"deleted": True, "id": ann_id}
    assert client.get(f"/api/announcements/{ann_id}").status_code == 404
    assert client.delete(f"/api/announcements/{ann_id}", headers=headers).status_code == 404


def test_pg_admin_session_cookie_crud_and_logout(client: TestClient) -> None:
    # Login via POST /admin/login
    login_resp = client.post(
        "/admin/login",
        data={"username": ADMIN_USER, "password": ADMIN_PASS, "next": "/admin"},
        follow_redirects=False,
    )
    assert login_resp.status_code == 303
    assert login_resp.headers["location"] == "/admin"
    assert SESSION_COOKIE_NAME in client.cookies
    assert FLASH_COOKIE_NAME in login_resp.cookies

    # Session cookie also unlocks JSON API writes
    api_via_cookie = client.post(
        "/api/announcements",
        json={
            "title": "Cookie Authenticated API Post",
            "body": "Verifies dual-mode API authentication with admin session cookie.",
            "category": "Event",
        },
    )
    assert api_via_cookie.status_code == 201
    cookie_ann_id = api_via_cookie.json()["id"]
    assert api_via_cookie.json()["author"] == ADMIN_USER
    assert api_via_cookie.json()["summary"]

    # Create announcement via Admin HTML form endpoint
    dept = database.list_departments()[1]
    create_form = client.post(
        "/admin/announcements/new",
        data={
            "title": "Admin Form Published Announcement",
            "summary": "Created through the browser admin form.",
            "body": "Detailed multi-line body.\n\nSecond paragraph.",
            "category": "Academic",
            "department_id": str(dept["id"]),
            "author": "Dean of Studies",
            "is_pinned": "on",
        },
        follow_redirects=False,
    )
    assert create_form.status_code == 303
    assert create_form.headers["location"] == "/admin"
    assert FLASH_COOKIE_NAME in create_form.cookies

    matches = database.list_announcements(q="Admin Form Published Announcement")
    assert len(matches) == 1
    created_id = matches[0]["id"]
    assert matches[0]["is_pinned"] is True
    assert matches[0]["department_id"] == dept["id"]

    # Edit announcement via Admin HTML form endpoint
    edit_form = client.post(
        f"/admin/announcements/{created_id}/edit",
        data={
            "title": "Admin Form Edited Announcement",
            "summary": "Updated summary text.",
            "body": "Updated body text.",
            "category": "Research",
            "department_id": "",
            "author": "Dean of Studies",
        },
        follow_redirects=False,
    )
    assert edit_form.status_code == 303
    assert edit_form.headers["location"] == "/admin"
    assert FLASH_COOKIE_NAME in edit_form.cookies

    edited = database.get_announcement(created_id)
    assert edited is not None
    assert edited["title"] == "Admin Form Edited Announcement"
    assert edited["category"] == "Research"
    assert edited["department_id"] is None
    assert edited["is_pinned"] is False

    # Delete both created announcements via Admin HTML delete endpoint
    for target_id in (created_id, cookie_ann_id):
        del_form = client.post(
            f"/admin/announcements/{target_id}/delete",
            follow_redirects=False,
        )
        assert del_form.status_code == 303
        assert del_form.headers["location"] == "/admin"
        assert FLASH_COOKIE_NAME in del_form.cookies
        assert database.get_announcement(target_id) is None

    # Logout clears cookie and revokes access
    logout_resp = client.post("/admin/logout", follow_redirects=False)
    assert logout_resp.status_code == 303
    assert logout_resp.headers["location"] == "/"
    assert FLASH_COOKIE_NAME in logout_resp.cookies

    after_logout = client.get("/admin", follow_redirects=False)
    assert after_logout.status_code == 303
    assert after_logout.headers["location"].startswith("/admin/login")


@pytest.mark.skipif(not TEMPLATES_PRESENT, reason="Frontend templates not yet present")
def test_pg_html_pages_render_db_records_and_admin_views(client: TestClient) -> None:
    # Public pages
    home = client.get("/")
    assert home.status_code == 200
    assert "UMBB" in home.text or "Boumerdes" in home.text
    assert "Spring 2026 Academic Calendar" in home.text

    depts = client.get("/departments")
    assert depts.status_code == 200
    assert "Computer Science" in depts.text
    assert "info@umbb-demo.dz" in depts.text

    anns = client.get("/announcements", params={"category": "Event"})
    assert anns.status_code == 200
    assert "Demo Day" in anns.text

    first_id = database.list_announcements()[0]["id"]
    detail = client.get(f"/announcements/{first_id}")
    assert detail.status_code == 200
    first_title = database.get_announcement(first_id)["title"]
    assert html.escape(first_title) in detail.text

    assert client.get("/announcements/999999").status_code == 404

    # Auth-required redirect emits info flash toast on login page
    auth_redirect = client.get("/admin", follow_redirects=True)
    assert auth_redirect.status_code == 200
    assert "Please sign in to access the admin area." in auth_redirect.text

    # Invalid login renders error with 401
    bad_login = client.post(
        "/admin/login",
        data={"username": ADMIN_USER, "password": "wrong", "next": "/admin"},
    )
    assert bad_login.status_code == 401
    assert "Invalid username or password." in bad_login.text

    # Valid login + render admin dashboard, new form, edit form, validation error, missing redirect, logout
    ok_login = client.post(
        "/admin/login",
        data={"username": ADMIN_USER, "password": ADMIN_PASS, "next": "/admin"},
        follow_redirects=True,
    )
    assert ok_login.status_code == 200
    assert f"Welcome back, {ADMIN_USER}." in ok_login.text

    new_form = client.get("/admin/announcements/new")
    assert new_form.status_code == 200

    edit_form = client.get(f"/admin/announcements/{first_id}/edit")
    assert edit_form.status_code == 200

    missing_edit = client.get("/admin/announcements/999999/edit", follow_redirects=True)
    assert missing_edit.status_code == 200
    assert "Announcement not found." in missing_edit.text

    invalid_submit = client.post(
        "/admin/announcements/new",
        data={
            "title": "",
            "summary": "Missing title",
            "body": "Body text",
            "category": "Academic",
            "author": "Admin",
        },
    )
    assert invalid_submit.status_code == 400
    assert "Title is required." in invalid_submit.text

    logout_page = client.post("/admin/logout", follow_redirects=True)
    assert logout_page.status_code == 200
    assert "You have been signed out." in logout_page.text
