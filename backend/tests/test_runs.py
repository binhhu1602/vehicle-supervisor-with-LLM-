import threading

import pytest

from .conftest import wait_for_status

RUN = {
    "scenario": "4way",
    "event_config": "scenarios/4way/events/special_vehicles_accident.yaml",
    "controller": "maxpressure",
    "num_seconds": 120,
}


def test_create_run_and_finish(client, admin):
    response = client.post("/api/runs", json=RUN, headers=admin)
    assert response.status_code == 201, response.text
    run = response.json()
    assert run["status"] == "queued" and run["sim_mode"] == "mock"
    assert run["event_config"] == "scenarios/4way/events/special_vehicles_accident.yaml"
    done = wait_for_status(client, admin, run["id"])
    assert done["status"] == "finished" and done["steps"] > 5
    detail = client.get(f"/api/runs/{run['id']}", headers=admin).json()
    assert detail["static_info"]["phase_count"] == 4
    assert detail["summary"]["metrics"]["regular"]["vehicles"] > 0
    steps = client.get(f"/api/runs/{run['id']}/steps", headers=admin).json()
    assert steps["total"] == done["steps"]
    first = steps["items"][0]
    assert first["state"]["occupancy_source"] == "detector" and first["decision"]["source"] == "maxpressure"
    listing = client.get("/api/runs?status=finished", headers=admin).json()
    assert listing["total"] == 1 and listing["items"][0]["id"] == run["id"]


def test_only_one_active_run(client, admin, settings):
    settings.mock_step_seconds = 0.05
    first = client.post("/api/runs", json={**RUN, "num_seconds": 3000}, headers=admin).json()
    second = client.post("/api/runs", json=RUN, headers=admin)
    assert second.status_code == 409 and second.json()["error"]["code"] == "RUN_ALREADY_ACTIVE"
    assert client.get("/api/health").json()["active_run_id"] == first["id"]
    client.post(f"/api/runs/{first['id']}/stop", headers=admin)
    assert wait_for_status(client, admin, first["id"])["status"] == "stopped"


def test_pause_resume_override_stop(client, admin, settings):
    settings.mock_step_seconds = 0.03
    run = client.post("/api/runs", json={**RUN, "num_seconds": 3000}, headers=admin).json()
    wait_for_status(client, admin, run["id"], ("running",))
    assert client.post(f"/api/runs/{run['id']}/pause", headers=admin).status_code == 200
    wait_for_status(client, admin, run["id"], ("paused",))
    assert client.post(f"/api/runs/{run['id']}/resume", headers=admin).status_code == 200
    wait_for_status(client, admin, run["id"], ("running",))
    bad = client.post(f"/api/runs/{run['id']}/override", json={"phase_id": 9, "hold_steps": 2}, headers=admin)
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "INVALID_PHASE"
    ok = client.post(f"/api/runs/{run['id']}/override", json={"phase_id": 1, "hold_steps": 2}, headers=admin)
    assert ok.status_code == 201 and ok.json()["phase_id"] == 1
    assert client.delete(f"/api/runs/{run['id']}/override", headers=admin).json()["phase_id"] is None
    assert len(client.get(f"/api/runs/{run['id']}/overrides", headers=admin).json()) == 2
    client.post(f"/api/runs/{run['id']}/stop", headers=admin)
    done = wait_for_status(client, admin, run["id"])
    assert done["status"] == "stopped"
    statuses = client.post(f"/api/runs/{run['id']}/pause", headers=admin)
    assert statuses.status_code == 409 and statuses.json()["error"]["code"] == "RUN_NOT_ACTIVE"


def test_override_applies_to_decisions(client, admin, settings):
    settings.mock_step_seconds = 0.05
    run = client.post("/api/runs", json={**RUN, "num_seconds": 3000}, headers=admin).json()
    wait_for_status(client, admin, run["id"], ("running",))
    client.post(f"/api/runs/{run['id']}/override", json={"phase_id": 3, "hold_steps": 2}, headers=admin)
    import time

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        items = client.get(f"/api/runs/{run['id']}/steps", headers=admin).json()["items"]
        overridden = [s for s in items if s["source"] == "manual_override"]
        if len(overridden) == 2:
            break
        time.sleep(0.05)
    client.post(f"/api/runs/{run['id']}/stop", headers=admin)
    wait_for_status(client, admin, run["id"])
    assert [s["phase_id"] for s in overridden] == [3, 3]
    assert overridden[0]["decision"]["override"]["user_id"]


@pytest.mark.parametrize(
    "payload,code",
    [
        ({"event_config": "../../etc/passwd"}, "EVENT_CONFIG_NOT_FOUND"),
        ({"event_config": "nope.yaml"}, "EVENT_CONFIG_NOT_FOUND"),
        ({"observation_source": "camera"}, "CAMERA_REQUIRED"),
        ({"camera_id": "cam_missing"}, "CAMERA_NOT_FOUND"),
    ],
)
def test_invalid_runs(client, admin, payload, code):
    response = client.post("/api/runs", json={**RUN, **payload}, headers=admin)
    assert response.status_code in (400, 404)
    assert response.json()["error"]["code"] == code


def test_llm_run_in_mock_mode_without_profile(client, admin):
    run = client.post("/api/runs", json={**RUN, "controller": "llm"}, headers=admin).json()
    done = wait_for_status(client, admin, run["id"])
    assert done["summary"]["llm_decisions"] > 0
    steps = client.get(f"/api/runs/{run['id']}/steps", headers=admin).json()["items"]
    assert any(s["decision"]["tool_calls"] for s in steps)


def test_compare_and_export(client, admin):
    ids = []
    for controller in ("llm", "maxpressure", "fixtime"):
        run = client.post("/api/runs", json={**RUN, "controller": controller}, headers=admin).json()
        wait_for_status(client, admin, run["id"])
        ids.append(run["id"])
    rows = client.get(f"/api/runs/compare?ids={','.join(ids)}", headers=admin).json()["rows"]
    assert [r["controller"] for r in rows] == ["llm", "maxpressure", "fixtime"]
    assert rows[0]["regular_travel_time"] < rows[2]["regular_travel_time"]
    assert rows[0]["llm_match_mp_rate"] is not None
    csv_text = client.get(f"/api/runs/{ids[0]}/export?format=csv", headers=admin).text
    assert csv_text.splitlines()[0].startswith("step,sim_time,phase_id")
    exported = client.get(f"/api/runs/{ids[0]}/export?format=json", headers=admin).json()
    assert exported["run"]["id"] == ids[0] and len(exported["steps"]) > 0
    assert client.get("/api/runs/compare?ids=", headers=admin).status_code == 400


def test_failed_session_is_recorded(settings, llm_client):
    from fastapi.testclient import TestClient

    from backend.app.main import create_app

    class Boom:
        def __init__(self, config, on_event):
            self.config = config

        def run(self):
            raise RuntimeError("SUMO not installed")

    app = create_app(settings, session_builder=lambda cfg, cb: Boom(cfg, cb))
    with TestClient(app) as client:
        headers = {
            "Authorization": "Bearer "
            + client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
        }
        run = client.post("/api/runs", json=RUN, headers=headers).json()
        done = wait_for_status(client, headers, run["id"])
        assert done["status"] == "failed" and "SUMO not installed" in done["error"]
    assert threading.active_count() >= 1
