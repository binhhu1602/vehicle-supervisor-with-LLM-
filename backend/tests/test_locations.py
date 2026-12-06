"""/locations: map points linked to a scenario and an optional camera."""

from .conftest import wait_for_status
from .test_resources import make_camera

HANOI = {"name": "Ngã tư Kim Mã", "address": "Kim Mã, Ba Đình", "latitude": 21.0316, "longitude": 105.8225}
RUN = {
    "scenario": "4way",
    "event_config": "scenarios/4way/events/special_vehicles_accident.yaml",
    "controller": "maxpressure",
    "num_seconds": 3000,
}


def test_location_crud_and_roles(client, admin, make_user):
    created = client.post("/api/locations", json=HANOI, headers=admin)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["id"].startswith("loc_") and body["scenario"] == "4way"
    assert body["camera_id"] is None and body["active_run_id"] is None and body["camera_running"] is False

    viewer = make_user("viewer")
    assert [loc["id"] for loc in client.get("/api/locations", headers=viewer).json()] == [body["id"]]
    assert client.post("/api/locations", json=HANOI, headers=viewer).status_code == 403
    assert client.patch(f"/api/locations/{body['id']}", json={"name": "x"}, headers=viewer).status_code == 403

    patched = client.patch(
        f"/api/locations/{body['id']}", json={"name": "Ngã ba Láng", "scenario": "3way"}, headers=admin
    ).json()
    assert patched["name"] == "Ngã ba Láng" and patched["scenario"] == "3way" and patched["latitude"] == 21.0316

    assert client.delete(f"/api/locations/{body['id']}", headers=admin).status_code == 204
    missing = client.get(f"/api/locations/{body['id']}", headers=admin)
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "LOCATION_NOT_FOUND"


def test_location_validates_coordinates_and_camera(client, admin):
    bad = client.post("/api/locations", json={**HANOI, "latitude": 91}, headers=admin)
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "VALIDATION_ERROR"

    unknown = client.post("/api/locations", json={**HANOI, "camera_id": "cam_nope"}, headers=admin)
    assert unknown.status_code == 404 and unknown.json()["error"]["code"] == "CAMERA_NOT_FOUND"

    camera = make_camera(client, admin, scenario="3way")
    mismatch = client.post("/api/locations", json={**HANOI, "camera_id": camera["id"]}, headers=admin)
    assert mismatch.status_code == 400 and mismatch.json()["error"]["code"] == "CAMERA_SCENARIO_MISMATCH"

    ok = client.post("/api/locations", json={**HANOI, "scenario": "3way", "camera_id": camera["id"]}, headers=admin)
    assert ok.status_code == 201 and ok.json()["camera_name"] == "Mock cam"
    unlinked = client.patch(f"/api/locations/{ok.json()['id']}", json={"camera_id": None}, headers=admin).json()
    assert unlinked["camera_id"] is None and unlinked["camera_name"] is None


def test_deleting_camera_unlinks_location(client, admin):
    camera = make_camera(client, admin)
    location = client.post("/api/locations", json={**HANOI, "camera_id": camera["id"]}, headers=admin).json()
    assert client.delete(f"/api/cameras/{camera['id']}", headers=admin).status_code == 204
    assert client.get(f"/api/locations/{location['id']}", headers=admin).json()["camera_id"] is None


def test_location_shows_active_run_and_camera(client, admin):
    camera = make_camera(client, admin)
    linked = client.post("/api/locations", json={**HANOI, "camera_id": camera["id"]}, headers=admin).json()
    other = client.post("/api/locations", json={**HANOI, "name": "Không camera"}, headers=admin).json()

    run = client.post("/api/runs", json={**RUN, "camera_id": camera["id"]}, headers=admin).json()
    wait_for_status(client, admin, run["id"], ("running",))
    by_id = {loc["id"]: loc for loc in client.get("/api/locations", headers=admin).json()}
    assert by_id[linked["id"]]["active_run_id"] == run["id"]
    assert by_id[linked["id"]]["active_run_status"] == "running"
    assert by_id[linked["id"]]["camera_running"] is True
    assert by_id[other["id"]]["active_run_id"] is None

    client.post(f"/api/runs/{run['id']}/stop", headers=admin)
    wait_for_status(client, admin, run["id"])
    assert client.get(f"/api/locations/{linked['id']}", headers=admin).json()["active_run_id"] is None
