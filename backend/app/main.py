"""FastAPI application factory for ExamGuard Local Server."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import secrets
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.assets import router as assets_router
from app.api.auth import app_key_id
from app.api.auth import router as auth_router
from app.api.exams import broadcast_exam_transition
from app.api.exams import router as exams_router
from app.api.health import router as system_router
from app.api.monitoring import router as monitoring_router
from app.api.paper import router as paper_router
from app.api.question_sets import router as question_sets_router
from app.api.questions import router as questions_router
from app.api.results import router as results_router
from app.api.rooms import router as rooms_router
from app.api.roster import router as roster_router
from app.api.updates import router as updates_router
from app.api.wifi import router as wifi_router
from app.api.ws import RoomConnectionManager
from app.api.ws import router as ws_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.migrate import upgrade_to_head
from app.db.models import Exam
from app.db.session import create_session_factory, create_sqlite_engine
from app.launcher.classroom_wifi import ClassroomWifi, this_laptops_radio
from app.security.auth import SlidingWindowRateLimiter, load_or_create_server_secret
from app.services.exam_service import has_open_exam
from app.services.interruption_service import MAX_SILENCE_S, mark_alive_or_interrupted
from app.services.monitoring_service import (
    evaluate_room_presence,
    flush_presence,
    get_room_monitoring_snapshot,
)
from app.services.presence_memory import PRESENCE
from app.services.update_service import updater_for

logger = logging.getLogger("examguard.app")

PRESENCE_FLUSH_TICKS = 5  # sweeper ticks every 2 s, so signals reach the disk every 10 s


def _resolve_static_dir(settings: Settings) -> Path | None:
    if settings.static_dir and settings.static_dir.exists():
        return settings.static_dir
    meipass = getattr(sys, "_MEIPASS", None)
    if isinstance(meipass, str):
        frozen_dist = Path(meipass) / "frontend" / "dist"
        if (frozen_dist / "admin" / "index.html").exists():
            return frozen_dist
    candidate = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if (candidate / "admin" / "index.html").exists():
        return candidate
    candidate_alt = Path(__file__).resolve().parents[3] / "frontend" / "dist"
    if (candidate_alt / "admin" / "index.html").exists():
        return candidate_alt
    return None


API_ROUTERS = (
    system_router,
    wifi_router,
    updates_router,
    auth_router,
    roster_router,
    rooms_router,
    exams_router,
    monitoring_router,
    results_router,
    paper_router,
    questions_router,
    question_sets_router,
    assets_router,
    ws_router,
)
STUDENT_PAGE_PATHS = frozenset({"join", "student"})


# The admin port listens on 127.0.0.1 only; checking Host stops web pages that reach it through a
# domain pointed at 127.0.0.1 (DNS rebinding).
ADMIN_HOSTS = ["127.0.0.1", "localhost"]


def serve_web_pages(app: FastAPI, dist: Path, *, bundles: tuple[str, ...]) -> None:
    """Serve the built pages: each bundle under /<name>/, every other path gets a page.

    The first bundle is the default page; the student bundle also answers /join and /student.
    """
    for name in bundles:
        assets = dist / name / "assets"
        if assets.is_dir():
            app.mount(f"/{name}/assets", StaticFiles(directory=assets), name=f"{name}-assets")

    @app.get("/favicon.ico", include_in_schema=False)
    def get_favicon_ico() -> FileResponse:
        ico_file = dist / bundles[0] / "favicon.ico"
        if ico_file.is_file():
            return FileResponse(
                ico_file, media_type="image/x-icon", headers={"Cache-Control": "public, max-age=86400"}
            )
        raise HTTPException(status_code=404, detail="Favicon not found")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> Response:
        if full_path.startswith("api/") or full_path.startswith("ws/"):
            raise HTTPException(status_code=404, detail="Not Found")
        first, _, rest = full_path.partition("/")
        if first in bundles and rest:
            root = (dist / first).resolve()
            target = (root / rest).resolve()
            if target.is_file() and target.is_relative_to(root):
                return FileResponse(target)
            raise HTTPException(status_code=404, detail="Not Found")

        if "student" in bundles and first in STUDENT_PAGE_PATHS:
            return FileResponse(dist / "student" / "index.html")
        return FileResponse(dist / bundles[0] / "index.html")


def create_app(settings: Settings | None = None, *, app_key: str | None = None) -> FastAPI:
    """The admin app. ``app_key`` is this launch's key (random when not given): see /auth/app-session."""
    resolved_settings = settings or get_settings()
    launch_key = app_key or secrets.token_hex(32)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        resolved_settings.ensure_data_dirs()
        configure_logging(resolved_settings.logs_dir, resolved_settings.log_level)

        upgrade_to_head(resolved_settings)
        engine = create_sqlite_engine(resolved_settings)
        session_factory = create_session_factory(engine)
        server_secret = load_or_create_server_secret(resolved_settings.data_dir)

        app.state.settings = resolved_settings
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.server_secret = server_secret
        app.state.join_rate_limiter = SlidingWindowRateLimiter(max_attempts=10, window_seconds=60)
        app.state.ws_manager = RoomConnectionManager()
        app.state.bound_port = resolved_settings.port
        app.state.classroom_wifi = ClassroomWifi(this_laptops_radio(), session_factory)

        app.state.updater = updater_for(resolved_settings, session_factory)

        PRESENCE.clear()
        with session_factory() as db:
            mark_alive_or_interrupted(db, now=datetime.now(UTC), startup=True)
        stop_event = asyncio.Event()

        async def _presence_sweeper() -> None:
            ticks = 0
            last_tick = datetime.now(UTC)
            while not stop_event.is_set():
                ticks += 1
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=2.0)
                    break
                except TimeoutError:
                    pass
                try:
                    on_busy = getattr(app.state, "on_busy", None)
                    if on_busy is not None:
                        with session_factory() as db:
                            on_busy(await run_in_threadpool(has_open_exam, db))
                    now = datetime.now(UTC)
                    just_woke_up = (now - last_tick).total_seconds() > MAX_SILENCE_S
                    last_tick = now
                    if just_woke_up or ticks % PRESENCE_FLUSH_TICKS == 0:
                        with session_factory() as db:
                            interrupted = await run_in_threadpool(
                                mark_alive_or_interrupted, db, now=now, startup=False
                            )
                            for ex_id in interrupted:
                                exam = db.get(Exam, ex_id)
                                if exam is not None:
                                    await broadcast_exam_transition(app, db, exam)
                            await run_in_threadpool(flush_presence, db)
                    with session_factory() as db:
                        running_ids = (
                            db.execute(select(Exam.id).where(Exam.status == "RUNNING"))
                            .scalars()
                            .all()
                        )
                    for ex_id in running_ids:
                        with session_factory() as db:
                            changed = await run_in_threadpool(evaluate_room_presence, db, exam_id=ex_id)
                            if changed:
                                snap = await run_in_threadpool(get_room_monitoring_snapshot, db, exam_id=ex_id)
                                await app.state.ws_manager.broadcast_teacher_snapshot(ex_id, snap)
                except Exception:
                    logger.exception("Presence sweeper iteration error")

        sweeper_task = asyncio.create_task(_presence_sweeper())
        logger.info("ExamGuard backend started (version=%s)", resolved_settings.app_version)
        try:
            yield
        finally:
            stop_event.set()
            sweeper_task.cancel()
            app.state.ws_manager.cancel_refreshes()
            with contextlib.suppress(asyncio.CancelledError):
                await sweeper_task
            with session_factory() as db:
                await run_in_threadpool(flush_presence, db)
            try:
                await run_in_threadpool(app.state.classroom_wifi.close)
            except Exception:
                logger.exception("Could not turn the classroom Wi-Fi off")
            engine.dispose()
            logger.info("ExamGuard backend stopped cleanly")

    app = FastAPI(
        title="ExamGuard Local Server",
        version=resolved_settings.app_version,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ADMIN_HOSTS)

    for api_router in API_ROUTERS:
        app.include_router(api_router)

    app.state.app_key_digest = hashlib.sha256(launch_key.encode("utf-8")).digest()
    app.state.app_key_id = app_key_id(launch_key)
    static_dir = _resolve_static_dir(resolved_settings)
    app.state.static_dir = static_dir
    if static_dir is not None:
        serve_web_pages(app, static_dir, bundles=("admin", "student"))

    return app


app = create_app()
