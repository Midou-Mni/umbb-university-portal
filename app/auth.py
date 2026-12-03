"""Authentication, signed session cookies, flash helpers, and API Basic Auth."""

from __future__ import annotations

import base64
import binascii
import hmac
from typing import Any

from fastapi import HTTPException, Request, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import FLASH_COOKIE_NAME, SESSION_COOKIE_NAME, get_settings

ALLOWED_FLASH_KINDS = frozenset({"success", "error", "info"})
_SESSION_SALT = "umbb-admin-session"
_FLASH_SALT = "umbb-flash-message"
_FLASH_MAX_AGE = 120


def _session_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().session_secret, salt=_SESSION_SALT)


def _flash_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().session_secret, salt=_FLASH_SALT)


def _is_https_request(request: Request) -> bool:
    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    if forwarded_proto:
        return forwarded_proto == "https"
    return request.url.scheme == "https"


def verify_credentials(username: str, password: str) -> bool:
    """Verify administrator username and password in constant time."""
    settings = get_settings()
    user_ok = hmac.compare_digest(
        username.encode("utf-8"),
        settings.admin_username.encode("utf-8"),
    )
    pass_ok = hmac.compare_digest(
        password.encode("utf-8"),
        settings.admin_password.encode("utf-8"),
    )
    return bool(user_ok & pass_ok)


def create_session_token(username: str) -> str:
    """Create a cryptographically signed session token for an authenticated admin."""
    return _session_serializer().dumps({"u": username})


def read_session_username(request: Request) -> str | None:
    """Validate the signed HTTP-only admin cookie and return the username, or None."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    settings = get_settings()
    try:
        payload: Any = _session_serializer().loads(token, max_age=settings.session_max_age)
    except (BadSignature, SignatureExpired):
        return None
    if not isinstance(payload, dict):
        return None
    username = payload.get("u")
    if not isinstance(username, str) or not username:
        return None
    if not hmac.compare_digest(
        username.encode("utf-8"),
        settings.admin_username.encode("utf-8"),
    ):
        return None
    return username


def set_session_cookie(response: Response, request: Request, username: str) -> None:
    """Attach the signed HTTP-only session cookie to an HTTP response."""
    settings = get_settings()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=create_session_token(username),
        max_age=settings.session_max_age,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request),
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    """Expire the administrator session cookie."""
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="lax")


def set_flash_cookie(response: Response, request: Request, kind: str, message: str) -> None:
    """Store a signed one-time flash notification in an HTTP-only cookie."""
    safe_kind = kind if kind in ALLOWED_FLASH_KINDS else "info"
    safe_message = message.strip()[:240]
    token = _flash_serializer().dumps({"kind": safe_kind, "message": safe_message})
    response.set_cookie(
        key=FLASH_COOKIE_NAME,
        value=token,
        max_age=_FLASH_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request),
        path="/",
    )


def clear_flash_cookie(response: Response) -> None:
    """Remove the one-time flash cookie after rendering."""
    response.delete_cookie(key=FLASH_COOKIE_NAME, path="/", samesite="lax")


def extract_flash(request: Request) -> tuple[dict[str, str] | None, bool]:
    """Read a flash message from the flash cookie or validated query params.

    Returns (flash_dict_or_none, has_flash_cookie_to_clear).
    """
    cookie_token = request.cookies.get(FLASH_COOKIE_NAME)
    if cookie_token:
        try:
            payload = _flash_serializer().loads(cookie_token, max_age=_FLASH_MAX_AGE)
            if isinstance(payload, dict):
                kind = str(payload.get("kind", "info"))
                message = str(payload.get("message", "")).strip()[:240]
                if kind in ALLOWED_FLASH_KINDS and message:
                    return {"kind": kind, "message": message}, True
        except (BadSignature, SignatureExpired):
            pass
        return None, True

    flash_kind = request.query_params.get("flash_kind", "").strip().lower()
    flash_msg = request.query_params.get("flash_msg", "").strip()[:240]
    if flash_kind in ALLOWED_FLASH_KINDS and flash_msg:
        return {"kind": flash_kind, "message": flash_msg}, False

    return None, False


def sanitize_next_url(next_url: str | None, default: str = "/admin") -> str:
    """Allow only safe relative redirect paths to prevent open redirects."""
    if not next_url:
        return default
    candidate = next_url.strip()
    if (
        not candidate.startswith("/")
        or candidate.startswith("//")
        or "\\" in candidate
        or "\r" in candidate
        or "\n" in candidate
    ):
        return default
    return candidate


def _parse_basic_auth_header(auth_header: str) -> tuple[str, str] | None:
    """Safely decode an HTTP Basic Authorization header."""
    scheme, _, encoded = auth_header.partition(" ")
    if scheme.lower() != "basic" or not encoded.strip():
        return None
    try:
        decoded = base64.b64decode(encoded.strip(), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None
    if ":" not in decoded:
        return None
    username, password = decoded.split(":", 1)
    return username, password


def require_api_admin(request: Request) -> str:
    """FastAPI dependency protecting JSON write endpoints via session cookie OR HTTP Basic Auth."""
    session_user = read_session_username(request)
    if session_user is not None:
        return session_user

    auth_header = request.headers.get("authorization", "")
    parsed = _parse_basic_auth_header(auth_header) if auth_header else None
    if parsed is not None:
        username, password = parsed
        if verify_credentials(username, password):
            return username

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Administrator authentication required.",
        headers={"WWW-Authenticate": 'Basic realm="UMBB Portal Admin"'},
    )
