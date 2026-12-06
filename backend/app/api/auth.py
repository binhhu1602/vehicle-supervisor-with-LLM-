from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app import __version__
from backend.app.deps import AppContext, current_user, get_ctx, get_db
from backend.app.errors import ApiError
from backend.app.models import User
from backend.app.schemas import Health, LoginRequest, TokenResponse, UserOut
from backend.app.security import create_token, verify_password

router = APIRouter(tags=["auth"])


@router.get("/health", response_model=Health)
def health(ctx: AppContext = Depends(get_ctx)) -> Health:
    return Health(
        status="ok",
        version=__version__,
        sim_mode=ctx.settings.sim_mode,  # type: ignore[arg-type]
        active_run_id=ctx.run_manager.active_run_id,
    )


@router.post("/auth/login", response_model=TokenResponse)
def login(body: LoginRequest, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(User.username == body.username))
    if user is None or not verify_password(body.password, user.password_hash):
        raise ApiError(401, "INVALID_CREDENTIALS", "Wrong username or password")
    if not user.is_active:
        raise ApiError(403, "USER_DISABLED", "This account is disabled")
    token = create_token(user.id, user.role, ctx.settings.jwt_secret, ctx.settings.jwt_expire_minutes)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)) -> User:
    return user
