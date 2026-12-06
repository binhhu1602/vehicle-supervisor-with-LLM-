import json
import time
from pathlib import Path
from types import SimpleNamespace

import jsonschema
import pytest
from fastapi.testclient import TestClient

from backend.app.config import REPO_ROOT, Settings
from backend.app.main import create_app

SCHEMA = json.loads((REPO_ROOT / "contracts" / "ws_messages.schema.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def ws_validator():
    return jsonschema.Draft202012Validator(SCHEMA)


class FakeLLMClient:
    def __init__(self, reply="OK", error: Exception | None = None):
        self.reply, self.error = reply, error
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **_):
        if self.error:
            raise self.error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.reply))])


@pytest.fixture
def scenarios_dir(tmp_path):
    """Copy of the scenario event files so tests can create new ones."""
    target = tmp_path / "scenarios"
    for scenario in ("3way", "4way"):
        events = target / scenario / "events"
        events.mkdir(parents=True)
        for path in (REPO_ROOT / "scenarios" / scenario / "events").glob("*.yaml"):
            (events / path.name).write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    return target


@pytest.fixture
def settings(tmp_path, scenarios_dir):
    return Settings(
        sim_mode="mock",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        jwt_secret="test-secret",
        admin_username="admin",
        admin_password="admin123",
        results_dir=str(tmp_path / "results"),
        mock_step_seconds=0.002,
        frontend_dist=str(tmp_path / "no_dist"),
        scenarios_dir=str(scenarios_dir),
        cors_origins=["http://localhost:5173"],
    )


@pytest.fixture
def llm_client():
    return {"client": FakeLLMClient()}


@pytest.fixture
def client(settings, llm_client):
    app = create_app(settings, llm_client_factory=lambda **_: llm_client["client"])
    with TestClient(app) as test_client:
        yield test_client


def login(client, username="admin", password="admin123") -> dict:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def admin(client):
    return login(client)


@pytest.fixture
def make_user(client, admin):
    def make(role: str, username: str | None = None) -> dict:
        username = username or f"{role}_user"
        response = client.post(
            "/api/users", json={"username": username, "password": "secret123", "role": role}, headers=admin
        )
        assert response.status_code == 201, response.text
        return login(client, username, "secret123")

    return make


def wait_for_status(client, headers, run_id, statuses=("finished", "stopped", "failed"), timeout=20.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        run = client.get(f"/api/runs/{run_id}", headers=headers).json()
        if run["status"] in statuses:
            return run
        time.sleep(0.02)
    raise AssertionError(f"run {run_id} did not reach {statuses}; last={run['status']}")


__all__ = ["FakeLLMClient", "login", "wait_for_status", "Path"]
