"""RunManager lifecycle: one run at a time under concurrency, camera cleanup, status written with the summary."""

import threading
import time

from fastapi.testclient import TestClient

from backend.app.main import create_app
from la_light.service.messages import message
from la_light.service.mock_session import MockSession

from .conftest import login, wait_for_status

RUN = {
    "scenario": "4way",
    "event_config": "special_vehicles_accident",
    "controller": "maxpressure",
    "num_seconds": 120,
}
CAMERA = {"name": "cam", "source_type": "mock", "scenario": "4way", "target_fps": 10}


def wait_camera(client, headers, camera_id, running: bool, timeout=10.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        camera = client.get(f"/api/cameras/{camera_id}", headers=headers).json()
        if camera["preview_running"] is running:
            return camera
        time.sleep(0.02)
    raise AssertionError(f"camera {camera_id} preview_running never became {running}")


def test_concurrent_starts_create_only_one_run(settings):
    """Two operators pressing Start at the same moment: exactly one run starts, the other gets 409."""
    settings.mock_step_seconds = 0.05

    def slow_builder(config, on_event):
        time.sleep(0.3)  # widen the window between the "no active run" check and the thread start
        return MockSession(config, on_event, step_seconds=settings.mock_step_seconds)

    with TestClient(create_app(settings, session_builder=slow_builder)) as client:
        headers = login(client)
        barrier = threading.Barrier(2)
        responses = []

        def post() -> None:
            barrier.wait()
            responses.append(client.post("/api/runs", json={**RUN, "num_seconds": 3000}, headers=headers))

        threads = [threading.Thread(target=post) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)

        codes = sorted(r.status_code for r in responses)
        assert codes == [201, 409], [r.text for r in responses]
        conflict = next(r for r in responses if r.status_code == 409)
        assert conflict.json()["error"]["code"] == "RUN_ALREADY_ACTIVE"
        assert client.get("/api/runs", headers=headers).json()["total"] == 1
        started = next(r for r in responses if r.status_code == 201).json()
        client.post(f"/api/runs/{started['id']}/stop", headers=headers)
        assert wait_for_status(client, headers, started["id"])["status"] == "stopped"


def test_camera_started_by_run_is_stopped_after_it(client, admin):
    camera = client.post("/api/cameras", json=CAMERA, headers=admin).json()
    assert camera["preview_running"] is False
    run = client.post(
        "/api/runs", json={**RUN, "observation_source": "fused", "camera_id": camera["id"]}, headers=admin
    ).json()
    assert wait_for_status(client, admin, run["id"])["status"] == "finished"
    # As soon as the API reports the run finished, its camera is stopped and a new run may start.
    assert client.get(f"/api/cameras/{camera['id']}", headers=admin).json()["preview_running"] is False
    assert client.get("/api/health").json()["active_run_id"] is None
    again = client.post("/api/runs", json=RUN, headers=admin)
    assert again.status_code == 201, again.text
    wait_for_status(client, admin, again.json()["id"])


def test_preview_left_running_survives_the_run(client, admin):
    camera = client.post("/api/cameras", json=CAMERA, headers=admin).json()
    assert client.post(f"/api/cameras/{camera['id']}/preview/start", headers=admin).json()["preview_running"]
    run = client.post(
        "/api/runs", json={**RUN, "observation_source": "fused", "camera_id": camera["id"]}, headers=admin
    ).json()
    assert wait_for_status(client, admin, run["id"])["status"] == "finished"
    time.sleep(0.2)  # give the worker thread time to run its cleanup
    assert client.get(f"/api/cameras/{camera['id']}", headers=admin).json()["preview_running"] is True
    client.post(f"/api/cameras/{camera['id']}/preview/stop", headers=admin)


def test_camera_is_stopped_when_the_run_cannot_start(settings):
    def broken_builder(config, on_event):
        raise ValueError("bad config")

    with TestClient(create_app(settings, session_builder=broken_builder)) as client:
        headers = login(client)
        camera = client.post("/api/cameras", json=CAMERA, headers=headers).json()
        response = client.post(
            "/api/runs", json={**RUN, "observation_source": "fused", "camera_id": camera["id"]}, headers=headers
        )
        assert response.status_code == 400 and response.json()["error"]["code"] == "INVALID_RUN_CONFIG"
        assert client.get(f"/api/cameras/{camera['id']}", headers=headers).json()["preview_running"] is False


def test_final_status_is_written_together_with_summary(settings):
    """Between the final run.status and run.summary, the API must not report 'finished' without a summary."""
    status_sent, release = threading.Event(), threading.Event()

    class GatedSession:
        def __init__(self, config, on_event):
            self.config, self.on_event = config, on_event

        def emit(self, kind, data):
            self.on_event(message(kind, self.config.run_id, data))

        def run(self):
            self.emit("run.status", {"status": "running", "error": None})
            self.emit("run.status", {"status": "finished", "error": None})
            status_sent.set()
            release.wait(10)
            self.emit(
                "run.summary",
                {"run_id": self.config.run_id, "status": "finished", "final_sim_time": 42.0, "steps": 0, "metrics": {}},
            )

        def stop(self):
            release.set()

    with TestClient(create_app(settings, session_builder=GatedSession)) as client:
        headers = login(client)
        run = client.post("/api/runs", json=RUN, headers=headers).json()
        assert status_sent.wait(10)
        middle = client.get(f"/api/runs/{run['id']}", headers=headers).json()
        assert middle["status"] == "running" and middle["summary"] is None
        release.set()
        done = wait_for_status(client, headers, run["id"])
        assert done["status"] == "finished"
        assert done["summary"]["final_sim_time"] == 42.0 and done["finished_at"] is not None


def test_run_without_summary_is_marked_failed(settings):
    class Silent:
        def __init__(self, config, on_event):
            self.config, self.on_event = config, on_event

        def run(self):
            self.on_event(message("run.status", self.config.run_id, {"status": "finished", "error": None}))

    with TestClient(create_app(settings, session_builder=Silent)) as client:
        headers = login(client)
        run = client.post("/api/runs", json=RUN, headers=headers).json()
        done = wait_for_status(client, headers, run["id"])
        assert done["status"] == "failed" and done["error"] == "Run ended without a summary"
