"""Settings from environment variables (and an optional .env file at the repo root)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def load_dotenv(path: Path = REPO_ROOT / ".env") -> None:
    """Minimal .env reader: KEY=VALUE lines; real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


def _env(key: str, default: str) -> str:
    return os.environ.get(key, default)


@dataclass
class Settings:
    sim_mode: str = field(default_factory=lambda: _env("SIM_MODE", "mock"))
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", f"sqlite:///{REPO_ROOT / 'smartlight.db'}"))
    jwt_secret: str = field(default_factory=lambda: _env("JWT_SECRET", "change-me"))
    jwt_expire_minutes: int = field(default_factory=lambda: int(_env("JWT_EXPIRE_MINUTES", "720")))
    fernet_key: str = field(default_factory=lambda: _env("FERNET_KEY", ""))
    admin_username: str = field(default_factory=lambda: _env("ADMIN_USERNAME", "admin"))
    admin_password: str = field(default_factory=lambda: _env("ADMIN_PASSWORD", "admin123"))
    vision_detector: str = field(default_factory=lambda: _env("VISION_DETECTOR", "mock"))
    results_dir: str = field(default_factory=lambda: _env("RESULTS_DIR", str(REPO_ROOT / "results")))
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip() for o in _env("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()
        ]
    )
    mock_step_seconds: float = field(default_factory=lambda: float(_env("MOCK_STEP_SECONDS", "0.5")))
    frontend_dist: str = field(default_factory=lambda: _env("FRONTEND_DIST", str(REPO_ROOT / "frontend" / "dist")))
    scenarios_dir: str = field(default_factory=lambda: _env("SCENARIOS_DIR", str(REPO_ROOT / "scenarios")))

    def __post_init__(self) -> None:
        if self.sim_mode not in ("mock", "real"):
            raise ValueError("SIM_MODE must be 'mock' or 'real'")
        if self.vision_detector not in ("mock", "custom"):
            raise ValueError("VISION_DETECTOR must be 'mock' or 'custom'")
