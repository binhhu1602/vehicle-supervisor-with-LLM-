"""Monitored locations shown on the map page (each one = a scenario + an optional camera)."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.deps import AppContext, admin_only, any_user, get_ctx, get_db
from backend.app.errors import ApiError
from backend.app.models import Camera, Location, Run, User
from backend.app.schemas import LocationCreate, LocationOut, LocationUpdate

router = APIRouter(prefix="/locations", tags=["locations"])


def _get(db: Session, location_id: str) -> Location:
    location = db.get(Location, location_id)
    if location is None:
        raise ApiError(404, "LOCATION_NOT_FOUND", f"Location {location_id} not found")
    return location


def _check_camera(db: Session, camera_id: str | None, scenario: str) -> None:
    if not camera_id:
        return
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise ApiError(404, "CAMERA_NOT_FOUND", f"Camera {camera_id} not found")
    if camera.scenario != scenario:
        raise ApiError(
            400, "CAMERA_SCENARIO_MISMATCH", f"Camera ROIs are for {camera.scenario}, location is {scenario}"
        )


def _active_run(ctx: AppContext, db: Session) -> Run | None:
    active_id = ctx.run_manager.active_run_id
    return db.get(Run, active_id) if active_id else None


def _out(location: Location, ctx: AppContext, active: Run | None) -> LocationOut:
    out = LocationOut.model_validate(location)
    if location.camera is not None:
        out.camera_name = location.camera.name
        out.camera_running = ctx.camera_service.is_running(location.camera_id)
        if active is not None and active.camera_id == location.camera_id:
            out.active_run_id, out.active_run_status = active.id, active.status
    return out


@router.get("", response_model=list[LocationOut])
def list_locations(
    ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db), _: User = Depends(any_user)
) -> list[LocationOut]:
    active = _active_run(ctx, db)
    return [_out(loc, ctx, active) for loc in db.scalars(select(Location).order_by(Location.created_at))]


@router.post("", response_model=LocationOut, status_code=201)
def create_location(
    body: LocationCreate,
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
) -> LocationOut:
    data = body.model_dump()
    data["camera_id"] = data["camera_id"] or None
    _check_camera(db, data["camera_id"], body.scenario)
    location = Location(**data)
    db.add(location)
    db.commit()
    db.refresh(location)
    return _out(location, ctx, _active_run(ctx, db))


@router.get("/{location_id}", response_model=LocationOut)
def get_location(
    location_id: str, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db), _: User = Depends(any_user)
) -> LocationOut:
    return _out(_get(db, location_id), ctx, _active_run(ctx, db))


@router.patch("/{location_id}", response_model=LocationOut)
def update_location(
    location_id: str,
    body: LocationUpdate,
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
) -> LocationOut:
    location = _get(db, location_id)
    changes = body.model_dump(exclude_unset=True)
    for key, value in changes.items():
        if key == "camera_id":
            location.camera_id = value or None
        elif value is not None:
            setattr(location, key, value)
    _check_camera(db, location.camera_id, location.scenario)
    db.commit()
    db.refresh(location)
    return _out(location, ctx, _active_run(ctx, db))


@router.delete("/{location_id}", status_code=204)
def delete_location(location_id: str, db: Session = Depends(get_db), _: User = Depends(admin_only)) -> None:
    db.delete(_get(db, location_id))
    db.commit()
