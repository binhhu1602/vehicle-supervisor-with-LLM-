"""FastAPI application factory. Run from the repo root:

uvicorn backend.app.main:app --reload --port 8000
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from loguru import logger
from sqlalchemy import select

from backend.app import __version__
from backend.app.api import auth, cameras, llm_profiles, locations, runs, scenarios, users, ws
from backend.app.config import Settings, load_dotenv
from backend.app.db import make_session_factory
from backend.app.deps import AppContext
from backend.app.errors import ApiError, install_error_handlers
from backend.app.models import User
from backend.app.security import SecretBox, hash_password
from backend.app.services.camera_service import CameraService
from backend.app.services.run_manager import RunManager


def openai_client_factory(api_key: str, base_url: str) -> Any:
    import httpx
    from openai import OpenAI

    return OpenAI(api_key=api_key, base_url=base_url, timeout=30.0, http_client=httpx.Client(trust_env=False))


def seed_admin(ctx: AppContext) -> None:
    with ctx.session_factory() as db:
        if db.scalar(select(User).limit(1)) is None:
            db.add(
                User(
                    username=ctx.settings.admin_username,
                    password_hash=hash_password(ctx.settings.admin_password),
                    role="admin",
                )
            )
            db.commit()
            logger.info("Created admin user {!r}", ctx.settings.admin_username)


def preload_libsumo() -> None:
    """Load libsumo before Python's sqlite3 is first used.

    On Windows the eclipse-sumo wheel ships a newer sqlite3.dll than Python's. Whichever
    loads first wins; if Python's older DLL is loaded first, importing libsumo later fails
    with "DLL load failed ... The specified procedure could not be found".
    """
    import sys

    if "_sqlite3" in sys.modules and "libsumo" not in sys.modules:
        logger.warning("sqlite3 was loaded before libsumo; SUMO may fail to start on Windows")
    try:
        import libsumo  # noqa: F401
    except Exception as exc:  # SUMO not installed: real runs will report the error when started
        logger.warning("libsumo not available ({}); real simulations will fail", exc)


def create_app(
    settings: Settings | None = None,
    *,
    llm_client_factory: Callable[..., Any] | None = None,
    session_builder: Callable | None = None,
) -> FastAPI:
    settings = settings or Settings()
    if settings.sim_mode == "real":
        preload_libsumo()
    session_factory = make_session_factory(settings.database_url)
    secrets = SecretBox(settings.fernet_key, settings.jwt_secret)
    camera_service = CameraService()
    run_manager = RunManager(settings, session_factory, secrets, camera_service, session_builder)
    ctx = AppContext(
        settings=settings,
        session_factory=session_factory,
        secrets=secrets,
        run_manager=run_manager,
        camera_service=camera_service,
        llm_client_factory=llm_client_factory or openai_client_factory,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        run_manager.bind_loop(asyncio.get_running_loop())
        run_manager.recover_orphans()
        seed_admin(ctx)
        logger.info("SmartLight {} started (SIM_MODE={})", __version__, settings.sim_mode)
        yield
        run_manager.shutdown()
        camera_service.shutdown()

    app = FastAPI(
        title="SmartLight Control Center API",
        version=__version__,
        lifespan=lifespan,
        description="Traffic signal control with LLM + camera. Contract: README_DOAN.md section 5.",
    )
    app.state.ctx = ctx
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for module in (auth, users, llm_profiles, cameras, locations, scenarios, runs):
        app.include_router(module.router, prefix="/api")
    app.include_router(ws.router)

    dist = Path(settings.frontend_dist)
    if (dist / "index.html").exists():  # serve the built frontend (single-container deployment)

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa(full_path: str):
            if full_path.startswith(("api/", "ws/")):
                raise ApiError(404, "NOT_FOUND", "Not found")
            target = (dist / full_path).resolve()
            if full_path and target.is_file() and dist.resolve() in target.parents:
                return FileResponse(target)
            return FileResponse(dist / "index.html")

    return app


_app: FastAPI | None = None


def __getattr__(name: str) -> Any:
    """`backend.app.main:app` is created lazily (PEP 562), so importing create_app in tests
    does not open the default database."""
    global _app
    if name == "app":
        if _app is None:
            load_dotenv()
            _app = create_app()
        return _app
    raise AttributeError(name)
