"""FastAPI dependencies: who is calling (from the session cookie or a Bearer
token), and what they are allowed to reach."""

from fastapi import Depends, Request

from app.core.context import Ctx
from app.core.db import get_db
from app.core.errors import forbidden, unauthorized
from app.services import auth as auth_service

SESSION_COOKIE = "basics_session"
DEVICE_COOKIE = "basics_device"

# Routes a person who must change their password can still use.
_ALLOWED_BEFORE_PASSWORD_CHANGE = ("/api/me", "/api/auth/", "/api/status")


def session_token(request: Request) -> str | None:
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return request.cookies.get(SESSION_COOKIE) or None


def client_info(request: Request) -> dict:
    return {
        "ip": request.client.host if request.client else "",
        "user_agent": request.headers.get("user-agent", ""),
    }


def require_user(request: Request) -> Ctx:
    token = session_token(request)
    if not token:
        raise unauthorized()

    ctx = auth_service.authenticate(get_db(), token)

    if ctx is None:
        raise unauthorized("Your session has expired. Please sign in again.")

    if ctx.must_change_password and not request.url.path.startswith(_ALLOWED_BEFORE_PASSWORD_CHANGE):
        if request.url.path != "/api/bootstrap":
            raise forbidden("Choose a new password first (Profile, Change password).")

    request.state.user_id = ctx.user_id
    return ctx


def require_roles(*roles: str):
    def dependency(ctx: Ctx = Depends(require_user)) -> Ctx:
        if ctx.role not in roles:
            raise forbidden("Your account type cannot do that.")
        return ctx

    return dependency


require_admin = require_roles("admin")
require_staff = require_roles("instructor", "admin")
require_instructor = require_roles("instructor")
require_student_like = require_roles("student", "rogue")
