"""FastAPI application for the UMBB Information & Announcement Portal."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Literal
from urllib.parse import quote

from fastapi import Depends, FastAPI, Form, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, field_validator

from app import database
from app.auth import (
    clear_flash_cookie,
    clear_session_cookie,
    extract_flash,
    read_session_username,
    require_api_admin,
    sanitize_next_url,
    set_flash_cookie,
    set_session_cookie,
    verify_credentials,
)
from app.config import CATEGORIES, STATIC_DIR, TEMPLATES_DIR, get_settings

CategoryLiteral = Literal["Academic", "Event", "Research", "Administrative"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize PostgreSQL schema and seed initial dataset on startup."""
    database.init_db()
    yield


app = FastAPI(
    title="UMBB Information & Announcement Portal",
    description="Dynamic University Information & Announcement Management System for Université M'hamed Bougara Boumerdes (UMBB)",
    version="1.0.0",
    lifespan=lifespan,
)

# check_dir=False ensures startup and tests succeed cleanly even before static assets exist.
app.mount("/static", StaticFiles(directory=str(STATIC_DIR), check_dir=False), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


# ---------------------------------------------------------------------------
# Pydantic Models for JSON API
# ---------------------------------------------------------------------------


class AnnouncementCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    summary: str | None = Field(default=None, max_length=400)
    body: str = Field(..., min_length=1)
    category: CategoryLiteral = "Academic"
    department_id: int | None = None
    author: str | None = Field(default=None, max_length=120)
    is_pinned: bool = False

    @field_validator("title", "body")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("summary", "author")
    @classmethod
    def _strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank when provided.")
        return cleaned


class AnnouncementUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    summary: str | None = Field(default=None, min_length=1, max_length=400)
    body: str | None = Field(default=None, min_length=1)
    category: CategoryLiteral | None = None
    department_id: int | None = None
    author: str | None = Field(default=None, min_length=1, max_length=120)
    is_pinned: bool | None = None

    @field_validator("title", "summary", "body", "author")
    @classmethod
    def _strip_non_empty(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _render_template(
    request: Request,
    template_name: str,
    *,
    active_nav: str,
    context: dict[str, Any] | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    """Render a Jinja2 template with the shared UMBB layout context."""
    settings = get_settings()
    admin_username = read_session_username(request)
    flash, should_clear_flash = extract_flash(request)

    full_context: dict[str, Any] = {
        "request": request,
        "active_nav": active_nav,
        "is_admin": admin_username is not None,
        "admin_username": admin_username,
        "env_label": settings.app_env_label,
        "flash": flash,
        "categories": list(CATEGORIES),
    }
    if context:
        full_context.update(context)

    response = templates.TemplateResponse(
        request=request,
        name=template_name,
        context=full_context,
        status_code=status_code,
    )
    if should_clear_flash:
        clear_flash_cookie(response)
    return response


def _redirect_to_login(request: Request, next_path: str | None = None) -> RedirectResponse:
    target = sanitize_next_url(next_path or request.url.path, "/admin")
    login_url = f"/admin/login?next={quote(target, safe='/')}"
    response = RedirectResponse(url=login_url, status_code=status.HTTP_303_SEE_OTHER)
    set_flash_cookie(response, request, "info", "Please sign in to access the admin area.")
    return response


def _redirect_admin_not_found(request: Request) -> RedirectResponse:
    response = RedirectResponse(url="/admin", status_code=status.HTTP_303_SEE_OTHER)
    set_flash_cookie(response, request, "error", "Announcement not found.")
    return response


def _parse_checkbox(value: str | None) -> bool:
    if value is None:
        return False
    return value.strip().lower() in {"1", "true", "on", "yes"}


def _validate_announcement_form(
    *,
    title: str,
    summary: str,
    body: str,
    category: str,
    department_id_raw: str,
    author: str,
    is_pinned_raw: str | None,
) -> tuple[dict[str, Any], str | None]:
    """Validate and normalize HTML form inputs for creating or editing an announcement."""
    cleaned_title = title.strip()
    cleaned_summary = summary.strip()
    cleaned_body = body.strip()
    cleaned_category = category.strip()
    cleaned_author = author.strip()
    is_pinned = _parse_checkbox(is_pinned_raw)

    parsed_dept_id: int | None = None
    dept_error: str | None = None
    dept_raw = department_id_raw.strip()
    if dept_raw:
        try:
            parsed_dept_id = int(dept_raw)
        except ValueError:
            dept_error = "Please select a valid department."

    form_data: dict[str, Any] = {
        "title": cleaned_title,
        "summary": cleaned_summary,
        "body": cleaned_body,
        "category": cleaned_category if cleaned_category in CATEGORIES else CATEGORIES[0],
        "department_id": parsed_dept_id,
        "author": cleaned_author,
        "is_pinned": is_pinned,
    }

    if not cleaned_title:
        return form_data, "Title is required."
    if len(cleaned_title) > 200:
        return form_data, "Title must be 200 characters or fewer."
    if not cleaned_summary:
        return form_data, "Summary is required."
    if len(cleaned_summary) > 400:
        return form_data, "Summary must be 400 characters or fewer."
    if not cleaned_body:
        return form_data, "Announcement body is required."
    if cleaned_category not in CATEGORIES:
        return form_data, f"Category must be one of: {', '.join(CATEGORIES)}."
    if not cleaned_author:
        return form_data, "Author name is required."
    if len(cleaned_author) > 120:
        return form_data, "Author must be 120 characters or fewer."
    if dept_error:
        return form_data, dept_error
    if parsed_dept_id is not None and database.get_department_by_id(parsed_dept_id) is None:
        return form_data, "Selected department does not exist."

    return form_data, None


def _derive_summary(body: str) -> str:
    collapsed = " ".join(body.split())
    if len(collapsed) <= 200:
        return collapsed
    return collapsed[:197].rstrip() + "..."


# ---------------------------------------------------------------------------
# Public HTML Routes
# ---------------------------------------------------------------------------


@app.get("/", response_class=HTMLResponse)
def home_page(request: Request) -> HTMLResponse:
    stats = database.get_stats()
    recent_announcements = database.list_announcements(limit=5)
    featured_departments = database.list_departments()
    return _render_template(
        request,
        "home.html",
        active_nav="home",
        context={
            "stats": stats,
            "recent_announcements": recent_announcements,
            "featured_departments": featured_departments,
        },
    )


@app.get("/departments", response_class=HTMLResponse)
def departments_page(request: Request) -> HTMLResponse:
    departments = database.list_departments()
    return _render_template(
        request,
        "departments.html",
        active_nav="departments",
        context={"departments": departments},
    )


@app.get("/announcements", response_class=HTMLResponse)
def announcements_page(
    request: Request,
    q: str = "",
    department: str = "",
    category: str = "",
) -> HTMLResponse:
    q_clean = q.strip()
    dept_clean = department.strip()
    cat_clean = category.strip()
    if cat_clean and cat_clean not in CATEGORIES:
        cat_clean = ""

    announcements = database.list_announcements(
        q=q_clean,
        department_slug=dept_clean,
        category=cat_clean,
    )
    departments = database.list_departments()
    return _render_template(
        request,
        "announcements.html",
        active_nav="announcements",
        context={
            "announcements": announcements,
            "departments": departments,
            "filters": {
                "q": q_clean,
                "department": dept_clean,
                "category": cat_clean,
            },
        },
    )


@app.get("/announcements/{announcement_id}", response_class=HTMLResponse)
def announcement_detail_page(request: Request, announcement_id: int) -> HTMLResponse:
    announcement = database.get_announcement(announcement_id)
    if announcement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Announcement not found.")

    related_announcements = database.list_related_announcements(
        announcement["id"],
        announcement["department_id"],
        announcement["category"],
        limit=3,
    )
    return _render_template(
        request,
        "announcement_detail.html",
        active_nav="announcements",
        context={
            "announcement": announcement,
            "related_announcements": related_announcements,
        },
    )


# ---------------------------------------------------------------------------
# Admin HTML Routes (Signed HTTP-Only Cookie Authentication)
# ---------------------------------------------------------------------------


@app.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(request: Request, next: str = "/admin") -> Response:
    next_url = sanitize_next_url(next, "/admin")
    if read_session_username(request) is not None:
        return RedirectResponse(url=next_url, status_code=status.HTTP_303_SEE_OTHER)

    return _render_template(
        request,
        "admin_login.html",
        active_nav="admin",
        context={"error": None, "next_url": next_url},
    )


@app.post("/admin/login", response_class=HTMLResponse)
def admin_login_submit(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    next: str = Form("/admin"),
) -> Response:
    next_url = sanitize_next_url(next, "/admin")
    cleaned_user = username.strip()

    if not verify_credentials(cleaned_user, password):
        error_msg = "Invalid username or password."
        return _render_template(
            request,
            "admin_login.html",
            active_nav="admin",
            context={
                "error": error_msg,
                "flash": {"kind": "error", "message": error_msg},
                "next_url": next_url,
            },
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    response = RedirectResponse(url=next_url, status_code=status.HTTP_303_SEE_OTHER)
    set_session_cookie(response, request, cleaned_user)
    set_flash_cookie(response, request, "success", f"Welcome back, {cleaned_user}.")
    return response


@app.post("/admin/logout")
def admin_logout(request: Request) -> RedirectResponse:
    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    clear_session_cookie(response)
    set_flash_cookie(response, request, "info", "You have been signed out.")
    return response


@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard(request: Request) -> Response:
    if read_session_username(request) is None:
        return _redirect_to_login(request, "/admin")

    announcements = database.list_announcements()
    departments = database.list_departments()
    stats = database.get_stats()
    return _render_template(
        request,
        "admin_dashboard.html",
        active_nav="admin",
        context={
            "announcements": announcements,
            "departments": departments,
            "stats": stats,
        },
    )


@app.get("/admin/announcements/new", response_class=HTMLResponse)
def admin_new_announcement_page(request: Request) -> Response:
    if read_session_username(request) is None:
        return _redirect_to_login(request, "/admin/announcements/new")

    departments = database.list_departments()
    return _render_template(
        request,
        "admin_form.html",
        active_nav="admin",
        context={
            "mode": "create",
            "announcement": None,
            "departments": departments,
            "error": None,
        },
    )


@app.post("/admin/announcements/new", response_class=HTMLResponse)
def admin_create_announcement(
    request: Request,
    title: str = Form(""),
    summary: str = Form(""),
    body: str = Form(""),
    category: str = Form("Academic"),
    department_id: str = Form(""),
    author: str = Form(""),
    is_pinned: str | None = Form(None),
) -> Response:
    if read_session_username(request) is None:
        return _redirect_to_login(request, "/admin/announcements/new")

    form_data, error = _validate_announcement_form(
        title=title,
        summary=summary,
        body=body,
        category=category,
        department_id_raw=department_id,
        author=author,
        is_pinned_raw=is_pinned,
    )
    if error is not None:
        return _render_template(
            request,
            "admin_form.html",
            active_nav="admin",
            context={
                "mode": "create",
                "announcement": form_data,
                "departments": database.list_departments(),
                "error": error,
                "flash": {"kind": "error", "message": error},
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    database.create_announcement(**form_data)
    response = RedirectResponse(url="/admin", status_code=status.HTTP_303_SEE_OTHER)
    set_flash_cookie(response, request, "success", "Announcement published.")
    return response


@app.get("/admin/announcements/{announcement_id}/edit", response_class=HTMLResponse)
def admin_edit_announcement_page(request: Request, announcement_id: int) -> Response:
    if read_session_username(request) is None:
        return _redirect_to_login(request, f"/admin/announcements/{announcement_id}/edit")

    announcement = database.get_announcement(announcement_id)
    if announcement is None:
        return _redirect_admin_not_found(request)

    return _render_template(
        request,
        "admin_form.html",
        active_nav="admin",
        context={
            "mode": "edit",
            "announcement": announcement,
            "departments": database.list_departments(),
            "error": None,
        },
    )


@app.post("/admin/announcements/{announcement_id}/edit", response_class=HTMLResponse)
def admin_update_announcement(
    request: Request,
    announcement_id: int,
    title: str = Form(""),
    summary: str = Form(""),
    body: str = Form(""),
    category: str = Form("Academic"),
    department_id: str = Form(""),
    author: str = Form(""),
    is_pinned: str | None = Form(None),
) -> Response:
    if read_session_username(request) is None:
        return _redirect_to_login(request, f"/admin/announcements/{announcement_id}/edit")

    existing = database.get_announcement(announcement_id)
    if existing is None:
        return _redirect_admin_not_found(request)

    form_data, error = _validate_announcement_form(
        title=title,
        summary=summary,
        body=body,
        category=category,
        department_id_raw=department_id,
        author=author,
        is_pinned_raw=is_pinned,
    )
    if error is not None:
        form_data["id"] = announcement_id
        return _render_template(
            request,
            "admin_form.html",
            active_nav="admin",
            context={
                "mode": "edit",
                "announcement": form_data,
                "departments": database.list_departments(),
                "error": error,
                "flash": {"kind": "error", "message": error},
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    updated = database.update_announcement(announcement_id, **form_data)
    if updated is None:
        return _redirect_admin_not_found(request)

    response = RedirectResponse(url="/admin", status_code=status.HTTP_303_SEE_OTHER)
    set_flash_cookie(response, request, "success", "Announcement updated.")
    return response


@app.post("/admin/announcements/{announcement_id}/delete")
def admin_delete_announcement(request: Request, announcement_id: int) -> RedirectResponse:
    if read_session_username(request) is None:
        return _redirect_to_login(request, "/admin")

    deleted = database.delete_announcement(announcement_id)
    if deleted is None:
        return _redirect_admin_not_found(request)

    response = RedirectResponse(url="/admin", status_code=status.HTTP_303_SEE_OTHER)
    set_flash_cookie(response, request, "success", "Announcement deleted.")
    return response


# ---------------------------------------------------------------------------
# Health & JSON API Routes
# ---------------------------------------------------------------------------


@app.get("/health")
def health_check() -> JSONResponse:
    settings = get_settings()
    ok, latency_ms, _err = database.check_db_health()
    if ok:
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "ok",
                "database": "connected",
                "environment": settings.app_env_label,
                "latency_ms": latency_ms,
            },
        )
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "status": "degraded",
            "database": "disconnected",
            "environment": settings.app_env_label,
            "latency_ms": latency_ms,
        },
    )


@app.get("/api/departments")
def api_list_departments() -> list[dict[str, Any]]:
    return database.list_departments()


@app.get("/api/announcements")
def api_list_announcements(
    q: str | None = None,
    department: str | None = None,
    category: str | None = None,
) -> list[dict[str, Any]]:
    return database.list_announcements(q=q, department_slug=department, category=category)


@app.get("/api/announcements/{announcement_id}")
def api_get_announcement(announcement_id: int) -> dict[str, Any]:
    announcement = database.get_announcement(announcement_id)
    if announcement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Announcement not found.")
    return announcement


@app.post("/api/announcements", status_code=status.HTTP_201_CREATED)
def api_create_announcement(
    payload: AnnouncementCreate,
    admin_user: str = Depends(require_api_admin),
) -> dict[str, Any]:
    if payload.department_id is not None:
        if database.get_department_by_id(payload.department_id) is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Specified department_id does not exist.",
            )

    summary = payload.summary if payload.summary is not None else _derive_summary(payload.body)
    author = payload.author if payload.author is not None else admin_user
    return database.create_announcement(
        title=payload.title,
        summary=summary,
        body=payload.body,
        category=payload.category,
        department_id=payload.department_id,
        author=author,
        is_pinned=payload.is_pinned,
    )


@app.put("/api/announcements/{announcement_id}")
def api_update_announcement(
    announcement_id: int,
    payload: AnnouncementUpdate,
    _admin_user: str = Depends(require_api_admin),
) -> dict[str, Any]:
    existing = database.get_announcement(announcement_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Announcement not found.")

    fields_set = payload.model_fields_set
    department_id = (
        payload.department_id
        if "department_id" in fields_set
        else existing["department_id"]
    )
    if department_id is not None:
        if database.get_department_by_id(department_id) is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Specified department_id does not exist.",
            )

    updated = database.update_announcement(
        announcement_id,
        title=payload.title if payload.title is not None else existing["title"],
        summary=payload.summary if payload.summary is not None else existing["summary"],
        body=payload.body if payload.body is not None else existing["body"],
        category=payload.category if payload.category is not None else existing["category"],
        department_id=department_id,
        author=payload.author if payload.author is not None else existing["author"],
        is_pinned=payload.is_pinned if payload.is_pinned is not None else existing["is_pinned"],
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Announcement not found.")
    return updated


@app.delete("/api/announcements/{announcement_id}")
def api_delete_announcement(
    announcement_id: int,
    _admin_user: str = Depends(require_api_admin),
) -> dict[str, Any]:
    deleted = database.delete_announcement(announcement_id)
    if deleted is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Announcement not found.")
    return {"deleted": True, "id": deleted["id"]}
