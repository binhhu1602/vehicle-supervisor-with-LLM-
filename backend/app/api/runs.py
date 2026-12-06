import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.deps import AppContext, any_user, get_ctx, get_db, operator_or_admin
from backend.app.errors import ApiError
from backend.app.models import OverrideLog, Run, RunStep, User
from backend.app.schemas import (
    CompareResult,
    OverrideLogOut,
    OverrideRequest,
    RunCreate,
    RunDetail,
    RunList,
    RunOut,
    StepList,
)
from backend.app.services.report_service import compare_row, export_csv, step_row

router = APIRouter(prefix="/runs", tags=["runs"])


def _get(db: Session, run_id: str) -> Run:
    run = db.get(Run, run_id)
    if run is None:
        raise ApiError(404, "RUN_NOT_FOUND", f"Run {run_id} not found")
    return run


def _steps(db: Session, run_id: str) -> list[RunStep]:
    return list(db.scalars(select(RunStep).where(RunStep.run_id == run_id).order_by(RunStep.step)))


@router.post("", response_model=RunOut, status_code=201)
def create_run(
    body: RunCreate,
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
    user: User = Depends(operator_or_admin),
) -> Run:
    return ctx.run_manager.start(db, body, user)


@router.get("", response_model=RunList)
def list_runs(
    status: str | None = None,
    scenario: str | None = None,
    controller: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(any_user),
) -> RunList:
    query = select(Run)
    if status:
        query = query.where(Run.status.in_(status.split(",")))
    if scenario:
        query = query.where(Run.scenario == scenario)
    if controller:
        query = query.where(Run.controller == controller)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = list(db.scalars(query.order_by(Run.created_at.desc()).offset(offset).limit(limit)))
    return RunList(items=[RunOut.model_validate(r) for r in items], total=total)


@router.get("/compare", response_model=CompareResult)
def compare_runs(
    ids: str = Query(..., description="Comma-separated run ids"),
    db: Session = Depends(get_db),
    _: User = Depends(any_user),
) -> CompareResult:
    run_ids = [i for i in ids.split(",") if i]
    if not 1 <= len(run_ids) <= 10:
        raise ApiError(400, "BAD_COMPARE", "Compare between 1 and 10 runs")
    return CompareResult(rows=[compare_row(_get(db, rid), _steps(db, rid)) for rid in run_ids])


@router.get("/{run_id}", response_model=RunDetail)
def get_run(run_id: str, db: Session = Depends(get_db), _: User = Depends(any_user)) -> Run:
    return _get(db, run_id)


@router.get("/{run_id}/steps", response_model=StepList)
def get_steps(
    run_id: str,
    from_step: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=5000),
    include_state: bool = True,
    db: Session = Depends(get_db),
    _: User = Depends(any_user),
) -> StepList:
    _get(db, run_id)
    query = select(RunStep).where(RunStep.run_id == run_id, RunStep.step >= from_step)
    total = db.scalar(select(func.count()).select_from(RunStep).where(RunStep.run_id == run_id)) or 0
    items = list(db.scalars(query.order_by(RunStep.step).limit(limit)))
    if not include_state:
        for item in items:
            db.expunge(item)
            item.state = None
    return StepList(items=items, total=total)  # type: ignore[arg-type]


@router.get("/{run_id}/overrides", response_model=list[OverrideLogOut])
def get_overrides(run_id: str, db: Session = Depends(get_db), _: User = Depends(any_user)) -> list[OverrideLog]:
    _get(db, run_id)
    return list(db.scalars(select(OverrideLog).where(OverrideLog.run_id == run_id).order_by(OverrideLog.id)))


@router.get(
    "/{run_id}/export", response_class=Response, responses={200: {"content": {"text/csv": {}, "application/json": {}}}}
)
def export_run(
    run_id: str,
    format: str = Query("csv", pattern="^(csv|json)$"),
    db: Session = Depends(get_db),
    _: User = Depends(any_user),
) -> Response:
    run = _get(db, run_id)
    steps = _steps(db, run_id)
    if format == "csv":
        return Response(
            export_csv(steps),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{run_id}_steps.csv"'},
        )
    body = {
        "run": json.loads(RunDetail.model_validate(run).model_dump_json()),
        "steps": [{**step_row(s), "state": s.state, "decision": s.decision} for s in steps],
    }
    return Response(
        json.dumps(body, ensure_ascii=False),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{run_id}.json"'},
    )


def _control(run_id: str, action: str, ctx: AppContext, db: Session) -> Run:
    _get(db, run_id)
    getattr(ctx.run_manager, action)(run_id)
    return _get(db, run_id)


@router.post("/{run_id}/pause", response_model=RunOut)
def pause_run(
    run_id: str, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db), _: User = Depends(operator_or_admin)
) -> Run:
    return _control(run_id, "pause", ctx, db)


@router.post("/{run_id}/resume", response_model=RunOut)
def resume_run(
    run_id: str, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db), _: User = Depends(operator_or_admin)
) -> Run:
    return _control(run_id, "resume", ctx, db)


@router.post("/{run_id}/stop", response_model=RunOut)
def stop_run(
    run_id: str, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db), _: User = Depends(operator_or_admin)
) -> Run:
    return _control(run_id, "stop", ctx, db)


@router.post("/{run_id}/override", response_model=OverrideLogOut, status_code=201)
def override(
    run_id: str,
    body: OverrideRequest,
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
    user: User = Depends(operator_or_admin),
) -> OverrideLog:
    _get(db, run_id)
    ctx.run_manager.override(run_id, body.phase_id, body.hold_steps, user.id)
    log = OverrideLog(run_id=run_id, user_id=user.id, phase_id=body.phase_id, hold_steps=body.hold_steps)
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


@router.delete("/{run_id}/override", response_model=OverrideLogOut)
def clear_override(
    run_id: str,
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
    user: User = Depends(operator_or_admin),
) -> OverrideLog:
    _get(db, run_id)
    ctx.run_manager.clear_override(run_id)
    log = OverrideLog(
        run_id=run_id, user_id=user.id, phase_id=None, hold_steps=0, created_at=datetime.now(timezone.utc)
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log
