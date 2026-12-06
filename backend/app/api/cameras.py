import asyncio

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.deps import AppContext, admin_only, any_user, get_ctx, get_db, operator_or_admin
from backend.app.errors import ApiError
from backend.app.models import Camera, CameraRoi, Run, User
from backend.app.schemas import CameraCreate, CameraObservation, CameraOut, CameraUpdate, RoiIn
from backend.app.services.camera_service import default_rois

router = APIRouter(prefix="/cameras", tags=["cameras"])


def _get(db: Session, camera_id: str) -> Camera:
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise ApiError(404, "CAMERA_NOT_FOUND", f"Camera {camera_id} not found")
    return camera


def _out(camera: Camera, ctx: AppContext) -> CameraOut:
    out = CameraOut.model_validate(camera)
    out.preview_running = ctx.camera_service.is_running(camera.id)
    return out


def _ensure_not_in_use(ctx: AppContext, db: Session, camera_id: str) -> None:
    active_id = ctx.run_manager.active_run_id
    if active_id and (run := db.get(Run, active_id)) and run.camera_id == camera_id:
        raise ApiError(409, "CAMERA_IN_USE", "The active run uses this camera")


def _check(source_type: str, uri: str) -> None:
    if source_type in ("video_file", "rtsp") and not uri:
        raise ApiError(400, "CAMERA_URI_REQUIRED", f"{source_type} cameras need a uri")


def _set_rois(camera: Camera, rois: list[RoiIn] | list[dict]) -> None:
    camera.rois.clear()
    for roi in rois:
        data = roi if isinstance(roi, dict) else roi.model_dump()
        camera.rois.append(CameraRoi(movement_id=data["movement_id"], polygon=data["polygon"]))


@router.get("", response_model=list[CameraOut])
def list_cameras(
    ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db), _: User = Depends(any_user)
) -> list[CameraOut]:
    return [_out(c, ctx) for c in db.scalars(select(Camera).order_by(Camera.created_at))]


@router.post("", response_model=CameraOut, status_code=201)
def create_camera(
    body: CameraCreate, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db), _: User = Depends(admin_only)
) -> CameraOut:
    _check(body.source_type, body.uri)
    data = body.model_dump(exclude={"rois"})
    if body.source_type == "mock":
        data["uri"] = body.scenario
        if body.rois is None:
            data["anchor"] = "center"  # mock scene is top-down
    camera = Camera(**data)
    _set_rois(camera, body.rois if body.rois is not None else default_rois(body.source_type, body.scenario))
    db.add(camera)
    db.commit()
    db.refresh(camera)
    return _out(camera, ctx)


@router.get("/{camera_id}", response_model=CameraOut)
def get_camera(
    camera_id: str, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db), _: User = Depends(any_user)
) -> CameraOut:
    return _out(_get(db, camera_id), ctx)


@router.patch("/{camera_id}", response_model=CameraOut)
def update_camera(
    camera_id: str,
    body: CameraUpdate,
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
) -> CameraOut:
    camera = _get(db, camera_id)
    for key, value in body.model_dump(exclude_unset=True, exclude={"rois"}).items():
        if value is not None:
            setattr(camera, key, value)
    if camera.source_type == "mock":
        camera.uri = camera.scenario
    _check(camera.source_type, camera.uri)
    if body.rois is not None:
        _set_rois(camera, body.rois)
    db.commit()
    db.refresh(camera)
    if ctx.camera_service.is_running(camera.id):  # apply new ROIs/settings to the running preview
        ctx.camera_service.start(camera)
    return _out(camera, ctx)


@router.delete("/{camera_id}", status_code=204)
def delete_camera(
    camera_id: str, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db), _: User = Depends(admin_only)
) -> None:
    camera = _get(db, camera_id)
    _ensure_not_in_use(ctx, db, camera_id)
    ctx.camera_service.stop(camera_id)
    db.delete(camera)
    db.commit()


@router.post("/{camera_id}/preview/start", response_model=CameraOut)
def start_preview(
    camera_id: str,
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
    _: User = Depends(operator_or_admin),
) -> CameraOut:
    camera = _get(db, camera_id)
    if camera.source_type == "sumo_screenshot":
        raise ApiError(400, "PREVIEW_UNAVAILABLE", "sumo_screenshot cameras only produce frames during a GUI run")
    ctx.camera_service.start(camera)
    return _out(camera, ctx)


@router.post("/{camera_id}/preview/stop", response_model=CameraOut)
def stop_preview(
    camera_id: str,
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
    _: User = Depends(operator_or_admin),
) -> CameraOut:
    camera = _get(db, camera_id)
    _ensure_not_in_use(ctx, db, camera_id)
    ctx.camera_service.stop(camera_id)
    return _out(camera, ctx)


@router.get("/{camera_id}/observation", response_model=CameraObservation)
def observation(
    camera_id: str, ctx: AppContext = Depends(get_ctx), db: Session = Depends(get_db), _: User = Depends(any_user)
) -> dict:
    _get(db, camera_id)
    pipeline = ctx.camera_service.get(camera_id)
    if pipeline is None:
        return {"camera_id": camera_id, "status": "offline", "movements": {}, "error": "Camera is not running"}
    return pipeline.latest_observation()


@router.get(
    "/{camera_id}/snapshot.jpg",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}}, 409: {"description": "Camera not running"}},
)
def snapshot(
    camera_id: str,
    annotated: bool = True,
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
    _: User = Depends(any_user),
) -> Response:
    _get(db, camera_id)
    pipeline = ctx.camera_service.get(camera_id)
    jpeg = pipeline.latest_jpeg(annotated) if pipeline else None
    if jpeg is None:
        raise ApiError(409, "NO_FRAME", "No frame yet: start the camera preview or a run that uses it")
    return Response(jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get(
    "/{camera_id}/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"multipart/x-mixed-replace": {}}}},
)
async def stream(
    camera_id: str,
    request: Request,
    annotated: bool = True,
    ctx: AppContext = Depends(get_ctx),
    db: Session = Depends(get_db),
    _: User = Depends(any_user),
) -> StreamingResponse:
    camera = _get(db, camera_id)
    period = 1.0 / max(1.0, min(camera.target_fps, 15.0))

    async def frames():
        last = None
        while not await request.is_disconnected():
            pipeline = ctx.camera_service.get(camera_id)
            jpeg = pipeline.latest_jpeg(annotated) if pipeline else None
            if jpeg is not None and jpeg is not last:
                last = jpeg
                yield (
                    b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(jpeg)).encode()
                    + b"\r\n\r\n"
                    + jpeg
                    + b"\r\n"
                )
            await asyncio.sleep(period)

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")
