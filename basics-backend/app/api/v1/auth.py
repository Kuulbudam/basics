"""Sign-in routes. The session lives in an HttpOnly cookie, so scripts on the
page (including any injected one) can never read it."""

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from app.core import ratelimit
from app.core.config import get_settings
from app.core.context import Ctx
from app.core.db import get_db
from app.core.deps import DEVICE_COOKIE, SESSION_COOKIE, client_info, require_user, session_token
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["Auth"])

TEN_MINUTES = 600
HOUR = 3600


class LoginBody(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)
    account_type: str | None = Field(default=None, max_length=20)


class VerifyBody(BaseModel):
    challenge_id: str = Field(min_length=1, max_length=64)
    code: str = Field(min_length=1, max_length=10)
    remember_device: bool = True


class SignupBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class PasswordBody(BaseModel):
    old_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


class ForgotBody(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ResetBody(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(max_length=200)


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _set_session(response: Response, result: dict) -> dict:
    """Move the token from the body into an HttpOnly cookie."""
    settings = get_settings()
    token = result.pop("token", None)
    device = result.pop("device_token", None)

    if token:
        response.set_cookie(
            SESSION_COOKIE, token, max_age=settings.session_hours * 3600, httponly=True,
            secure=settings.cookie_secure, samesite=settings.cookie_samesite, path="/",
            domain=settings.cookie_domain or None,
        )
        result["signed_in"] = True
    if device:
        response.set_cookie(
            DEVICE_COOKIE, device, max_age=settings.trusted_device_days * 86400, httponly=True,
            secure=settings.cookie_secure, samesite=settings.cookie_samesite, path="/api/auth",
            domain=settings.cookie_domain or None,
        )
    return result


def _clear_session(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        SESSION_COOKIE, path="/", secure=settings.cookie_secure, httponly=True,
        samesite=settings.cookie_samesite, domain=settings.cookie_domain or None,
    )


@router.post("/login")
def login(body: LoginBody, request: Request, response: Response):
    """Step 1. Returns a challenge (when email codes are on) or signs in."""
    db = get_db()
    email = body.email.strip().lower()
    ratelimit.hit(db, f"login:ip:{_ip(request)}", 30, TEN_MINUTES)
    ratelimit.hit(db, f"login:email:{email}", 10, TEN_MINUTES)
    result = auth_service.login(
        db, body.email, body.password, body.account_type,
        device_token=request.cookies.get(DEVICE_COOKIE), client=client_info(request),
    )
    return _set_session(response, result)


@router.post("/verify")
def verify(body: VerifyBody, request: Request, response: Response):
    """Step 2. Exchange the emailed code for a session."""
    db = get_db()
    ratelimit.hit(db, f"verify:ip:{_ip(request)}", 30, TEN_MINUTES)
    result = auth_service.verify_code(
        db, body.challenge_id, body.code, remember_device=body.remember_device,
        client=client_info(request),
    )
    return _set_session(response, result)


@router.post("/signup")
def signup(body: SignupBody, request: Request, response: Response):
    """Rogue learners create their own account. School accounts are created by the school's administrator."""
    db = get_db()
    ratelimit.hit(db, f"signup:ip:{_ip(request)}", 5, HOUR, "Too many new accounts from this network. Try again later.")
    result = auth_service.signup_rogue(db, body.name, body.email, body.password, client=client_info(request))
    return _set_session(response, result)


@router.post("/logout")
def logout(request: Request, response: Response):
    token = session_token(request)
    if token:
        auth_service.logout(get_db(), token)
    _clear_session(response)
    return {"ok": True}


@router.post("/change-password")
def change_password(body: PasswordBody, request: Request, response: Response, ctx: Ctx = Depends(require_user)):
    db = get_db()
    ratelimit.hit(db, f"pwchange:user:{ctx.user_id}", 10, HOUR)
    auth_service.change_password(db, ctx, body.old_password, body.new_password)
    # Every other device is signed out; this one gets a fresh session.
    return _set_session(response, {"ok": True, **auth_service.reopen_session(db, ctx.user_id, client_info(request))})


@router.post("/forgot")
def forgot(body: ForgotBody, request: Request):
    """Email a link to choose a new password. Same answer whether or not the account exists."""
    db = get_db()
    ratelimit.hit(db, f"forgot:ip:{_ip(request)}", 5, HOUR)
    ratelimit.hit(db, f"forgot:email:{body.email.strip().lower()}", 3, HOUR)
    return auth_service.request_password_reset(db, body.email)


@router.post("/reset")
def reset(body: ResetBody, request: Request):
    db = get_db()
    ratelimit.hit(db, f"reset:ip:{_ip(request)}", 10, HOUR)
    auth_service.reset_password(db, body.token, body.new_password)
    return {"ok": True}
