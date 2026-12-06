"""Real SUMO runs. Skipped unless SUMO + TransSimHub are installed: pytest -m sumo.

TSHub starts SUMO with `--random`, so two runs (CLI or session) give different
phase sequences. We therefore check invariants instead of comparing sequences.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from la_light.service.config import RunConfig
from la_light.service.messages import max_pressure
from la_light.service.session import SimulationSession

ROOT = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.sumo

try:
    import tshub  # noqa: F401

    HAVE_SUMO = bool(os.environ.get("SUMO_HOME"))
except ImportError:
    HAVE_SUMO = False


@pytest.mark.skipif(not HAVE_SUMO, reason="SUMO/TransSimHub not installed")
@pytest.mark.parametrize("scenario", ["3way", "4way"])
def test_session_maxpressure_real_sumo(scenario, tmp_path, ws_validator):
    event_config = str(ROOT / f"scenarios/{scenario}/events/special_vehicles_accident.yaml")
    events = []
    config = RunConfig(
        run_id="run_sumo",
        scenario=scenario,
        event_config_path=event_config,
        controller="maxpressure",
        num_seconds=240,
        output_dir=str(tmp_path),
    )
    summary = SimulationSession(config, events.append).run()
    assert summary.status == "finished", summary.error
    assert summary.termination_reason == "time_limit"
    for event in events:
        ws_validator.validate(event)

    static = next(e["data"] for e in events if e["type"] == "run.static")
    states = [e["data"] for e in events if e["type"] == "step.state"]
    decisions = [e["data"] for e in events if e["type"] == "step.decision"]
    assert len(states) == len(decisions) == summary.steps > 20
    for state, decision in zip(states, decisions, strict=True):
        assert decision["phase_id"] == decision["mp_phase_id"]
        if scenario == "4way":  # 4way has no permissive movements: phase structure == core MP sets
            expected, _ = max_pressure(static["phase_movements"], state["occupancy"])
            assert decision["phase_id"] == expected
    # the 4way/3way accident config inserts an ambulance at t=20 and an accident at t=150
    codes = {e["data"]["code"] for e in events if e["type"] == "event.alert"}
    assert "EMERGENCY_APPROACHING" in codes and "ACCIDENT" in codes
    assert summary.metrics["all"]["vehicles"] > 0
    assert Path(summary.tripinfo_path).exists()


@pytest.mark.skipif(not HAVE_SUMO, reason="SUMO/TransSimHub not installed")
def test_cli_still_runs(tmp_path):
    """NFR06: the original CLI keeps working next to the service layer."""
    log = tmp_path / "cli.jsonl"
    subprocess.run(
        [
            sys.executable,
            "run_fixtime.py",
            "--scenario",
            "4way",
            "--event-config",
            "scenarios/4way/events/special_vehicles.yaml",
            "--num-seconds",
            "60",
            "--trip-info",
            str(tmp_path / "cli.tripinfo.xml"),
            "--decision-log",
            str(log),
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    assert len(log.read_text().splitlines()) >= 2
