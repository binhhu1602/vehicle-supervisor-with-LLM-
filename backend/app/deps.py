"""Request dependencies: app context, DB session, current user and role checks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from collections.abc import Callable, Iterator

from fastapi import Depends, Request
from sqlalchemy.orm import Session, sessionmaker

from backend.app.config import Settings
from backend.app.errors import ApiError
from backend.app.models import User
from backend.app.security import SecretBox, decode_token


@dataclass
class AppContext:
    settings: Settings
    session_factory: sessionmaker
    secrets: SecretBox
    run_manager: Any
    camera_service: Any
    llm_client_factory: Callable[..., Any]


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx


def get_db(ctx: AppContext = Depends(get_ctx)) -> Iterator[Session]:
    db = ctx.session_factory()
    try:
        yield db
    finally:
        db.close()


def user_from_token(token: str | None, ctx: AppContext, db: Session) -> User:
    if not token:
        raise ApiError(401, "UNAUTHORIZED", "Missing access token")
    payload = decode_token(token, ctx.settings.jwt_secret)
    if not payload:
        raise ApiError(401, "UNAUTHORIZED", "Invalid or expired token")
    user = db.get(User, payload.get("sub"))
    if user is None or not user.is_active:
        raise ApiError(401, "UNAUTHORIZED", "User not found or disabled")
    return user


def current_user(request: Request, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db)) -> User:
    """Bearer header, or ?token= (needed by <img>/MJPEG tags that cannot send headers)."""
    header = request.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else request.query_params.get("token")
    return user_from_token(token, ctx, db)


def require_roles(*roles: str) -> Callable[..., User]:
    def checker(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise ApiError(403, "FORBIDDEN", f"Requires role: {', '.join(roles)}")
        return user

    return checker


admin_only = require_roles("admin")
operator_or_admin = require_roles("admin", "operator")
any_user = current_user
