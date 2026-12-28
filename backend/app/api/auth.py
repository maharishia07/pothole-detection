"""Sign-up and sign-in go through Supabase Auth; this API never stores a password.

Bot protection: when CAPTCHA is on in Supabase (Cloudflare Turnstile), it checks `captcha_token`.
Attempts are also limited per address and per account.
"""

import hashlib

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.ratelimit import check_rate
from app.core.security import CurrentUser

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Login(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(min_length=1, max_length=72)
    captcha_token: str | None = Field(None, max_length=4096)


class Register(Login):
    password: str = Field(min_length=10, max_length=72)
    name: str = Field(min_length=1, max_length=120)


def caller_address(request: Request) -> str:
    # Behind Vercel the connection comes from its proxy, which writes this header itself; callers cannot set it.
    # Anywhere else a caller could, so there it is ignored.
    if get_settings().behind_vercel:
        return request.headers.get("x-vercel-forwarded-for", "unknown")
    return request.client.host if request.client else "unknown"


def call_auth(path: str, request: Request, body: Login, extra: dict) -> dict:
    settings = get_settings()
    account = hashlib.sha256(body.email.lower().encode()).hexdigest()[:32]
    check_rate(f"auth-ip:{caller_address(request)}", settings.rate_auth_per_min)
    check_rate(f"auth-account:{account}", settings.rate_auth_per_min)
    try:
        answer = httpx.post(f"{settings.supabase_url}/auth/v1/{path}", timeout=10,
                            headers={"apikey": settings.supabase_publishable_key},
                            json={"email": body.email, "password": body.password, **extra,
                                  "gotrue_meta_security": {"captcha_token": body.captcha_token}})
    except httpx.HTTPError as error:
        raise HTTPException(503, "Sign-in service is unavailable. Try again shortly.") from error
    if answer.status_code == 429:
        raise HTTPException(429, "Too many attempts. Wait a minute and try again.", headers={"Retry-After": "60"})
    if answer.status_code >= 500:
        raise HTTPException(503, "Sign-in service is unavailable. Try again shortly.")
    data = answer.json()
    if answer.is_error:
        code = data.get("error_code") or ""
        if code == "captcha_failed":
            raise HTTPException(400, "The robot check failed. Try again.")
        if code == "weak_password":
            raise HTTPException(422, "Choose a stronger password.")
        if code == "email_not_confirmed":
            raise HTTPException(403, "Confirm your e-mail address first.")
        # The same words whether or not the account exists.
        raise HTTPException(401 if path.startswith("token") else 400,
                            "Wrong e-mail or password." if path.startswith("token") else "Could not create this account.")
    return data


def session_of(data: dict) -> dict | None:
    if not data.get("access_token"):
        return None
    return {k: data[k] for k in ("access_token", "refresh_token", "expires_in", "token_type")}


@router.post("/register", status_code=201)
def register(body: Register, request: Request) -> dict:
    data = call_auth("signup", request, body, {"data": {"name": body.name}})
    session = session_of(data)
    return {"session": session, "needs_email_confirmation": session is None}


@router.post("/login")
def login(body: Login, request: Request) -> dict:
    return {"session": session_of(call_auth("token?grant_type=password", request, body, {}))}


@router.get("/me")
def me(user: CurrentUser) -> dict:
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role, "department_id": user.department_id}
