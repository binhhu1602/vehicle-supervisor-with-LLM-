from time import perf_counter

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.deps import AppContext, admin_only, get_ctx, get_db, operator_or_admin
from backend.app.errors import ApiError
from backend.app.models import LLMProfile, User
from backend.app.schemas import LLMProfileCreate, LLMProfileOut, LLMProfileUpdate, LLMTestResult
from backend.app.security import key_hint

router = APIRouter(prefix="/llm-profiles", tags=["llm-profiles"])


def _get(db: Session, profile_id: str) -> LLMProfile:
    profile = db.get(LLMProfile, profile_id)
    if profile is None:
        raise ApiError(404, "LLM_PROFILE_NOT_FOUND", f"LLM profile {profile_id} not found")
    return profile


@router.get("", response_model=list[LLMProfileOut])
def list_profiles(db: Session = Depends(get_db), _: User = Depends(operator_or_admin)) -> list[LLMProfile]:
    """Operators can list profiles (to pick one for a run); only admins can change them."""
    return list(db.scalars(select(LLMProfile).order_by(LLMProfile.created_at)))


@router.post("", response_model=LLMProfileOut, status_code=201)
def create_profile(
    body: LLMProfileCreate,
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
    admin: User = Depends(admin_only),
) -> LLMProfile:
    data = body.model_dump(exclude={"api_key"})
    profile = LLMProfile(
        **data,
        api_key_encrypted=ctx.secrets.encrypt(body.api_key),
        api_key_hint=key_hint(body.api_key),
        created_by=admin.id,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@router.patch("/{profile_id}", response_model=LLMProfileOut)
def update_profile(
    profile_id: str,
    body: LLMProfileUpdate,
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
) -> LLMProfile:
    profile = _get(db, profile_id)
    for key, value in body.model_dump(exclude_unset=True, exclude={"api_key"}).items():
        if value is not None:
            setattr(profile, key, value)
    if body.api_key:
        profile.api_key_encrypted = ctx.secrets.encrypt(body.api_key)
        profile.api_key_hint = key_hint(body.api_key)
    db.commit()
    db.refresh(profile)
    return profile


@router.delete("/{profile_id}", status_code=204)
def delete_profile(profile_id: str, db: Session = Depends(get_db), _: User = Depends(admin_only)) -> None:
    db.delete(_get(db, profile_id))
    db.commit()


@router.post("/{profile_id}/test", response_model=LLMTestResult)
def test_profile(
    profile_id: str, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db), _: User = Depends(admin_only)
) -> LLMTestResult:
    """Send one tiny chat request to check endpoint, model and key."""
    profile = _get(db, profile_id)
    started = perf_counter()
    try:
        client = ctx.llm_client_factory(
            api_key=ctx.secrets.decrypt(profile.api_key_encrypted), base_url=profile.base_url
        )
        response = client.chat.completions.create(
            model=profile.model,
            messages=[{"role": "user", "content": "Reply with the single word OK."}],
            max_tokens=5,
            temperature=0,
            **({"extra_body": profile.extra_body} if profile.extra_body else {}),
        )
        text = (response.choices[0].message.content or "").strip()
        return LLMTestResult(
            ok=True, latency_ms=round((perf_counter() - started) * 1000, 1), message=f"Model replied: {text[:80]!r}"
        )
    except Exception as exc:
        return LLMTestResult(
            ok=False,
            latency_ms=round((perf_counter() - started) * 1000, 1),
            message=f"{type(exc).__name__}: {str(exc)[:300]}",
        )
