from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from trium.api.deps import SESSION_COOKIE, CurrentUser, Db, require_csrf_header
from trium.auth import ratelimit
from trium.auth.sessions import SESSION_LIFETIME, authenticate, create_session, revoke_session
from trium.settings import get_settings

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    role: str


def _user_out(user) -> UserOut:
    return UserOut(id=user.id, email=user.email, display_name=user.display_name, role=user.role.value)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/login", response_model=UserOut, dependencies=[Depends(require_csrf_header)])
def login(body: LoginIn, request: Request, response: Response, db: Db) -> UserOut:
    ip = _client_ip(request)
    if ratelimit.is_blocked(body.email, ip):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Muitas tentativas. Tente novamente em 15 minutos."
        )
    user = authenticate(db, body.email, body.password)
    if user is None:
        ratelimit.record_failure(body.email, ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha incorretos.")
    ratelimit.reset(body.email, ip)
    token = create_session(db, user, user_agent=request.headers.get("user-agent"))
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=get_settings().cookie_secure or get_settings().cookie_samesite == "none",
        samesite=get_settings().cookie_samesite,
        path="/",
    )
    return _user_out(user)


@router.post("/logout", status_code=204, dependencies=[Depends(require_csrf_header)])
def logout(request: Request, db: Db) -> Response:
    revoke_session(db, request.cookies.get(SESSION_COOKIE))
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return _user_out(user)
