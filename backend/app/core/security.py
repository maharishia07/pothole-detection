"""Who is calling, and may they. Supabase Auth signs the token; the role comes from our own table on
every request, so removing someone's access takes effect at once."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.complaints.workflow import MANAGERS, OFFICER, STAFF, SUPER_ADMIN
from app.core import db
from app.core.config import get_settings
from app.core.ratelimit import check_rate

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class User:
    id: UUID
    name: str
    email: str | None
    role: str
    department_id: UUID | None

    @property
    def is_manager(self) -> bool:
        return self.role in MANAGERS

    @property
    def is_staff(self) -> bool:
        return self.role in STAFF

    def complaint_scope(self) -> tuple[str, dict]:
        """SQL condition on `c` limiting complaints to the ones this person may see."""
        if self.is_manager:
            return "true", {}
        if self.role == OFFICER and self.department_id:
            return "c.assigned_department_id = :scope_department", {"scope_department": self.department_id}
        return "false", {}


@lru_cache
def jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{get_settings().supabase_url}/auth/v1/.well-known/jwks.json", cache_keys=True, timeout=5)


def decode_token(token: str) -> dict:
    settings = get_settings()
    algorithm = jwt.get_unverified_header(token).get("alg")
    # The key type decides the algorithm, never the token: an HS256 token is only ever checked
    # against the shared secret, and only when one is configured.
    if algorithm == "HS256" and settings.supabase_jwt_secret:
        key, algorithms = settings.supabase_jwt_secret, ["HS256"]
    elif algorithm in ("ES256", "RS256"):
        key, algorithms = jwks_client().get_signing_key_from_jwt(token).key, ["ES256", "RS256"]
    else:
        raise jwt.InvalidAlgorithmError("unsupported algorithm")
    return jwt.decode(token, key, algorithms=algorithms, audience="authenticated",
                      issuer=f"{settings.supabase_url}/auth/v1", leeway=10,
                      options={"require": ["exp", "sub", "aud", "iss"]})


def current_user(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> User:
    denied = HTTPException(401, "Sign in to continue.", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise denied
    try:
        claims = decode_token(credentials.credentials)
        user_id = UUID(claims["sub"])
    except jwt.PyJWKClientConnectionError as error:
        raise HTTPException(503, "Sign-in service is unavailable. Try again shortly.") from error
    except (jwt.PyJWTError, ValueError) as error:
        raise denied from error
    if claims.get("is_anonymous"):
        raise denied

    settings = get_settings()
    reading = request.method in ("GET", "HEAD")
    with db.transaction() as conn:
        found = db.row(conn, "select id, name, email, role, department_id from users where id = :id and is_active", id=user_id)
    if found is None:
        raise HTTPException(403, "This account is not active.")
    # Camera frames have their own, higher limit in the detections routes.
    if not request.url.path.startswith("/api/detections"):
        check_rate(f"{'read' if reading else 'write'}:{user_id}",
                   settings.rate_read_per_min if reading else settings.rate_write_per_min)
    request.state.user_id = str(user_id)
    return User(**found)


CurrentUser = Annotated[User, Depends(current_user)]


def require(*roles: str) -> Callable[[User], User]:
    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Your role cannot do this.")
        return user
    return check


Staff = Annotated[User, Depends(require(*STAFF))]
Manager = Annotated[User, Depends(require(*MANAGERS))]
SuperAdmin = Annotated[User, Depends(require(SUPER_ADMIN))]
