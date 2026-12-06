from pathlib import Path

import yaml
from fastapi import APIRouter, Depends

from backend.app.deps import AppContext, any_user, get_ctx, operator_or_admin
from backend.app.errors import ApiError
from backend.app.models import User
from backend.app.schemas import EventConfigCreate, EventConfigDetail, EventFileInfo, ScenarioOut
from backend.app.services.run_manager import display_path, resolve_event_config
from la_light.env.event_config import EventConfig
from la_light.service.mock_session import MOCK_LAYOUTS

router = APIRouter(prefix="/scenarios", tags=["scenarios"])
SCENARIOS = ("3way", "4way")


def _scenario(name: str) -> str:
    if name not in SCENARIOS:
        raise ApiError(404, "SCENARIO_NOT_FOUND", f"Scenario {name!r} not found (3way, 4way)")
    return name


def _edges(scenario: str) -> list[str]:
    """Incoming edges and their reverse (outgoing) edges of the junction."""
    incoming = {m.split("--")[0] for m in MOCK_LAYOUTS[scenario]["lanes"]}
    return sorted(incoming | {e[1:] if e.startswith("-") else "-" + e for e in incoming})


def _info(path: Path, scenarios_dir: str) -> EventFileInfo:
    config = EventConfig(path)
    return EventFileInfo(
        name=path.stem,
        path=display_path(path, scenarios_dir),
        accidents=len(config.accidents),
        special_vehicles=len(config.special_vehicles),
        sensor_failures=len(config.sensor_failures),
    )


@router.get("", response_model=list[ScenarioOut])
def list_scenarios(ctx: AppContext = Depends(get_ctx), _: User = Depends(any_user)) -> list[ScenarioOut]:
    result = []
    for name in SCENARIOS:
        events_dir = Path(ctx.settings.scenarios_dir) / name / "events"
        files = sorted(events_dir.glob("*.y*ml")) if events_dir.exists() else []
        layout = MOCK_LAYOUTS[name]
        result.append(
            ScenarioOut(
                name=name,
                movements=sorted(layout["lanes"]),  # type: ignore[arg-type]
                phase_movements=layout["phase_movements"],
                edges=_edges(name),
                event_configs=[_info(p, ctx.settings.scenarios_dir) for p in files],
            )
        )
    return result


@router.get("/{scenario}/events/{name}", response_model=EventConfigDetail)
def get_event_config(
    scenario: str, name: str, ctx: AppContext = Depends(get_ctx), _: User = Depends(any_user)
) -> EventConfigDetail:
    path = resolve_event_config(ctx.settings.scenarios_dir, _scenario(scenario), name)
    text = path.read_text(encoding="utf-8")
    return EventConfigDetail(
        name=path.stem,
        path=display_path(path, ctx.settings.scenarios_dir),
        content=yaml.safe_load(text) or {},
        yaml=text,
    )


@router.post("/{scenario}/events", response_model=EventConfigDetail, status_code=201)
def create_event_config(
    scenario: str, body: EventConfigCreate, ctx: AppContext = Depends(get_ctx), _: User = Depends(operator_or_admin)
) -> EventConfigDetail:
    _scenario(scenario)
    path = Path(ctx.settings.scenarios_dir) / scenario / "events" / f"{body.name}.yaml"
    if path.exists():
        raise ApiError(409, "EVENT_CONFIG_EXISTS", f"{path.name} already exists")
    edges, movements = set(_edges(scenario)), set(MOCK_LAYOUTS[scenario]["lanes"])
    problems = []
    for vehicle in body.special_vehicles:
        problems += [f"{vehicle.id}: unknown edge {e}" for e in vehicle.route if e not in edges]
    for accident in body.accidents:
        if accident.edge_id not in edges:
            problems.append(f"{accident.id}: unknown edge {accident.edge_id}")
    for failure in body.sensor_failures:
        if failure.detector_id not in movements or failure.detector_id.endswith("--r"):
            problems.append(f"{failure.id}: detector_id must be a straight/left movement of {scenario}")
    ids = [e.id for e in [*body.special_vehicles, *body.accidents, *body.sensor_failures]]
    if len(ids) != len(set(ids)):
        problems.append("event ids must be unique")
    if not ids:
        problems.append("add at least one event")
    if problems:
        raise ApiError(400, "INVALID_EVENT_CONFIG", "; ".join(problems), {"problems": problems})
    content = {
        "SPECIAL_VEHICLES": [v.model_dump() for v in body.special_vehicles] or None,
        "ACCIDENTS": [a.model_dump() for a in body.accidents] or None,
        "SENSOR_FAILURES": [f.model_dump() for f in body.sensor_failures] or None,
    }
    content = {key: value for key, value in content.items() if value}
    text = f"# {scenario}: created from SmartLight. Times are seconds from simulation start.\n" + yaml.safe_dump(
        content, sort_keys=False, allow_unicode=True
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    try:
        EventConfig(path)  # same parser the simulation uses
    except Exception as exc:
        path.unlink(missing_ok=True)
        raise ApiError(400, "INVALID_EVENT_CONFIG", str(exc)) from exc
    return EventConfigDetail(
        name=path.stem, path=display_path(path, ctx.settings.scenarios_dir), content=content, yaml=text
    )
