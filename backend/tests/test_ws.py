import pytest
from starlette.websockets import WebSocketDisconnect

RUN = {"scenario": "3way", "event_config": "special_vehicles_accident", "controller": "llm", "num_seconds": 400}


def token(headers):
    return headers["Authorization"].split()[1]


def test_ws_streams_contract_messages(client, admin, settings, ws_validator):
    settings.mock_step_seconds = 0.01
    run = client.post("/api/runs", json=RUN, headers=admin).json()
    messages = []
    with client.websocket_connect(f"/ws/runs/{run['id']}?token={token(admin)}") as ws:
        ws.send_json({"type": "ping"})
        while True:
            msg = ws.receive_json()
            messages.append(msg)
            if msg["type"] == "run.summary":
                break
    for msg in messages:
        ws_validator.validate(msg)
    types = [m["type"] for m in messages]
    assert "pong" in types and "run.static" in types and "step.state" in types and "step.decision" in types
    assert types.index("run.summary") == len(types) - 1
    codes = {m["data"]["code"] for m in messages if m["type"] == "event.alert"}
    assert {"EMERGENCY_APPROACHING", "ACCIDENT", "SENSOR_FAILURE"} <= codes


def test_ws_late_join_gets_snapshot(client, admin, ws_validator):
    from .conftest import wait_for_status

    run = client.post("/api/runs", json={**RUN, "num_seconds": 60}, headers=admin).json()
    wait_for_status(client, admin, run["id"])
    with client.websocket_connect(f"/ws/runs/{run['id']}?token={token(admin)}") as ws:
        received = [ws.receive_json() for _ in range(5)]
    assert [m["type"] for m in received] == ["run.status", "run.static", "step.state", "step.decision", "run.summary"]
    assert received[0]["data"]["status"] == "finished"
    for msg in received:
        ws_validator.validate(msg)


def test_ws_rejects_bad_token_and_unknown_run(client, admin):
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect("/ws/runs/run_x?token=bad") as ws:
            ws.receive_json()
    assert exc.value.code == 4401
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(f"/ws/runs/run_missing?token={token(admin)}") as ws:
            ws.receive_json()
    assert exc.value.code == 4404
