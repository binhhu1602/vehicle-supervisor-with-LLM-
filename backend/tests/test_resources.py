"""LLM profiles, cameras, scenarios/events, and the OpenAPI contract."""

import time

from .conftest import FakeLLMClient, wait_for_status

PROFILE = {
    "name": "DeepSeek",
    "model": "deepseek-chat",
    "base_url": "https://api.deepseek.com/v1",
    "api_key": "sk-secret-abcd",
    "extra_body": {"thinking": {"type": "disabled"}},
}


def test_llm_profile_crud_hides_key(client, admin, make_user):
    created = client.post("/api/llm-profiles", json=PROFILE, headers=admin)
    assert created.status_code == 201
    body = created.json()
    assert body["api_key_hint"] == "…abcd" and "api_key" not in body
    profile_id = body["id"]
    operator = make_user("operator")
    assert len(client.get("/api/llm-profiles", headers=operator).json()) == 1
    assert client.post("/api/llm-profiles", json=PROFILE, headers=operator).status_code == 403
    patched = client.patch(
        f"/api/llm-profiles/{profile_id}", json={"api_key": "sk-new-wxyz", "temperature": 0.5}, headers=admin
    ).json()
    assert patched["api_key_hint"] == "…wxyz" and patched["temperature"] == 0.5
    assert client.delete(f"/api/llm-profiles/{profile_id}", headers=admin).status_code == 204
    assert client.get("/api/llm-profiles", headers=admin).json() == []


def test_llm_profile_test_endpoint(client, admin, llm_client):
    profile_id = client.post("/api/llm-profiles", json=PROFILE, headers=admin).json()["id"]
    ok = client.post(f"/api/llm-profiles/{profile_id}/test", headers=admin).json()
    assert ok["ok"] is True and "OK" in ok["message"]
    llm_client["client"] = FakeLLMClient(error=ConnectionError("unreachable"))
    failed = client.post(f"/api/llm-profiles/{profile_id}/test", headers=admin).json()
    assert failed["ok"] is False and "unreachable" in failed["message"]


def test_api_key_encrypted_at_rest(client, admin, settings):
    import sqlite3

    client.post("/api/llm-profiles", json=PROFILE, headers=admin)
    db_path = settings.database_url.replace("sqlite:///", "")
    stored = sqlite3.connect(db_path).execute("select api_key_encrypted from llm_profiles").fetchone()[0]
    assert "sk-secret" not in stored


def make_camera(client, admin, **overrides):
    body = {"name": "Mock cam", "source_type": "mock", "scenario": "4way", "target_fps": 20, **overrides}
    response = client.post("/api/cameras", json=body, headers=admin)
    assert response.status_code == 201, response.text
    return response.json()


def test_camera_crud_and_default_rois(client, admin):
    camera = make_camera(client, admin)
    assert len(camera["rois"]) == 12 and camera["anchor"] == "center" and camera["uri"] == "4way"
    updated = client.patch(
        f"/api/cameras/{camera['id']}",
        json={"rois": [{"movement_id": "E0--s", "polygon": [[0, 0], [0.5, 0], [0.5, 0.5]]}]},
        headers=admin,
    ).json()
    assert len(updated["rois"]) == 1
    bad = client.patch(
        f"/api/cameras/{camera['id']}",
        json={"rois": [{"movement_id": "nope", "polygon": [[0, 0], [2, 0], [0.5, 0.5]]}]},
        headers=admin,
    )
    assert bad.status_code == 422
    assert client.post("/api/cameras", json={"name": "x", "source_type": "rtsp"}, headers=admin).status_code == 400
    assert client.delete(f"/api/cameras/{camera['id']}", headers=admin).status_code == 204


def test_camera_preview_snapshot_and_observation(client, admin):
    camera = make_camera(client, admin)
    assert client.get(f"/api/cameras/{camera['id']}/snapshot.jpg", headers=admin).status_code == 409
    started = client.post(f"/api/cameras/{camera['id']}/preview/start", headers=admin).json()
    assert started["preview_running"] is True
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        snap = client.get(f"/api/cameras/{camera['id']}/snapshot.jpg", headers=admin)
        if snap.status_code == 200:
            break
        time.sleep(0.05)
    assert snap.headers["content-type"] == "image/jpeg" and snap.content[:2] == b"\xff\xd8"
    obs = client.get(f"/api/cameras/{camera['id']}/observation", headers=admin).json()
    assert obs["status"] in ("ok", "degraded") and obs["total_detections"] > 0
    stopped = client.post(f"/api/cameras/{camera['id']}/preview/stop", headers=admin).json()
    assert stopped["preview_running"] is False


def test_custom_detector_start_failure_is_reported(client, admin):
    camera = make_camera(client, admin, detector="custom", detector_options={"model_path": "models/missing.pt"})
    response = client.post(f"/api/cameras/{camera['id']}/preview/start", headers=admin)
    assert response.status_code == 400 and response.json()["error"]["code"] == "CAMERA_START_FAILED"
    assert "missing.pt" in response.json()["error"]["message"]


def test_run_with_camera_observation(client, admin, ws_validator):
    camera = make_camera(client, admin)
    run = client.post(
        "/api/runs",
        json={
            "scenario": "4way",
            "event_config": "special_vehicles",
            "controller": "llm",
            "observation_source": "camera",
            "camera_id": camera["id"],
            "num_seconds": 80,
        },
        headers=admin,
    )
    assert run.status_code == 201, run.text
    done = wait_for_status(client, admin, run.json()["id"])
    assert done["status"] == "finished"
    steps = client.get(f"/api/runs/{done['id']}/steps", headers=admin).json()["items"]
    assert all(s["state"]["occupancy_source"] == "camera" for s in steps)
    assert any(s["state"]["camera"]["status"] != "offline" for s in steps)
    mismatch = client.post(
        "/api/runs",
        json={
            "scenario": "3way",
            "event_config": "special_vehicles",
            "controller": "maxpressure",
            "camera_id": camera["id"],
        },
        headers=admin,
    )
    assert mismatch.json()["error"]["code"] == "CAMERA_SCENARIO_MISMATCH"


def test_scenarios_and_event_configs(client, admin, make_user, scenarios_dir):
    scenarios = client.get("/api/scenarios", headers=admin).json()
    four = next(s for s in scenarios if s["name"] == "4way")
    assert len(four["movements"]) == 12 and "-E2" in four["edges"]
    assert {c["name"] for c in four["event_configs"]} >= {"special_vehicles", "special_vehicles_accident"}
    detail = client.get("/api/scenarios/4way/events/special_vehicles_accident", headers=admin).json()
    assert detail["content"]["ACCIDENTS"][0]["id"] == "accident_01"

    body = {
        "name": "demo_events",
        "special_vehicles": [{"id": "amb_1", "depart_time": 10, "route": ["E0", "-E2"]}],
        "accidents": [{"id": "acc_1", "depart_time": 60, "edge_id": "-E1", "lane_index": 1, "position": 120}],
        "sensor_failures": [{"id": "sf_1", "depart_time": 30, "detector_id": "E2--s"}],
    }
    viewer = make_user("viewer")
    assert client.post("/api/scenarios/4way/events", json=body, headers=viewer).status_code == 403
    created = client.post("/api/scenarios/4way/events", json=body, headers=admin)
    assert created.status_code == 201, created.text
    assert (scenarios_dir / "4way" / "events" / "demo_events.yaml").exists()
    assert client.post("/api/scenarios/4way/events", json=body, headers=admin).status_code == 409
    bad = client.post(
        "/api/scenarios/4way/events",
        json={
            "name": "bad",
            "accidents": [{"id": "a", "depart_time": 1, "edge_id": "E9", "position": 1}],
            "sensor_failures": [{"id": "s", "depart_time": 1, "detector_id": "E0--r"}],
        },
        headers=admin,
    )
    assert bad.status_code == 400 and len(bad.json()["error"]["details"]["problems"]) == 2
    run = client.post(
        "/api/runs",
        json={"scenario": "4way", "event_config": "demo_events", "controller": "maxpressure", "num_seconds": 40},
        headers=admin,
    )
    assert run.status_code == 201


def test_openapi_contract_is_current():
    from backend.scripts.export_openapi import TARGET, build

    assert TARGET.exists(), "run: python -m backend.scripts.export_openapi"
    assert TARGET.read_text(encoding="utf-8") == build(), "contracts/openapi.json is stale: re-export it"
