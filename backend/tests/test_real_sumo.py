"""SIM_MODE=real through the API (needs SUMO + TransSimHub): pytest -m sumo.

Also guards the Windows sqlite3.dll/libsumo load-order bug (see main.preload_libsumo).
"""

import os

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app

from .conftest import login, wait_for_status

pytestmark = pytest.mark.sumo
try:
    import tshub  # noqa: F401

    HAVE_SUMO = bool(os.environ.get("SUMO_HOME"))
except ImportError:
    HAVE_SUMO = False


@pytest.mark.skipif(not HAVE_SUMO, reason="SUMO/TransSimHub not installed")
def test_real_run_with_camera(settings, ws_validator):
    settings.sim_mode = "real"
    with TestClient(create_app(settings)) as client:
        headers = login(client)
        camera = client.post(
            "/api/cameras",
            json={"name": "m", "source_type": "mock", "scenario": "4way", "target_fps": 10},
            headers=headers,
        ).json()
        run = client.post(
            "/api/runs",
            json={
                "scenario": "4way",
                "event_config": "special_vehicles_accident",
                "controller": "maxpressure",
                "observation_source": "fused",
                "camera_id": camera["id"],
                "num_seconds": 240,
            },
            headers=headers,
        ).json()
        done = wait_for_status(client, headers, run["id"], timeout=120)
        assert done["status"] == "finished", done["error"]
        assert done["summary"]["metrics"]["regular"]["vehicles"] > 0
        steps = client.get(f"/api/runs/{run['id']}/steps", headers=headers).json()["items"]
        assert any(s["state"]["emergency_vehicles"] for s in steps)
        assert any(s["state"]["accidents"] for s in steps)
        assert any((s["state"]["camera"] or {}).get("status") == "ok" for s in steps)
