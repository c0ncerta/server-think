from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.api_errors import (
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.scheduler import RefreshScheduler
from app.core.settings import get_runtime_role, get_settings
from app.database import SessionLocal
from app.dependencies import get_ingest_service
from app.routers import admin, auth, calendar, config, health, manual_odds, match_analysis_v2, team_map, tournaments, traffic, user_bets
from app.services.runtime_registry import get_refresh_job_coordinator, get_scheduler_controller, resolve_refresh_job_backend
from app.services.scheduler_runtime import MemorySchedulerController

logger = logging.getLogger(__name__)

settings = get_settings()
runtime_role = get_runtime_role()


def _startup_refresh() -> None:
    """Auto-refresh data on startup (runs in background thread)."""
    competitions = settings.scheduler_competitions_list
    markets = settings.scheduler_markets_list
    now_utc = datetime.now(timezone.utc)
    season = settings.refresh_season(competitions=competitions, now_utc=now_utc)

    try:
        ingest_service = get_ingest_service()
        with SessionLocal() as db:
            ingest_service.refresh_matches(db, competitions=competitions, season=season)
            ingest_service.refresh_odds_stake(db, competitions=competitions, markets=markets, window_days=7)
            from app.services.user_bet_settlement_service import settle_pending_user_bets

            settle_pending_user_bets(db)
        logger.info('AUTO_REFRESH_ON_START completed competitions=%s season=%s', competitions, season)
    except Exception as exc:  # pragma: no cover
        logger.exception('AUTO_REFRESH_ON_START failed: %s', exc)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: startup and shutdown hooks."""
    backend = resolve_refresh_job_backend()
    coordinator = None
    scheduler_controller = None

    if settings.AUTO_REFRESH_ON_START and backend == 'memory':
        threading.Thread(target=_startup_refresh, daemon=True, name='startup-refresh').start()
        logger.info('AUTO_REFRESH_ON_START dispatched in background')

    coordinator = get_refresh_job_coordinator()
    app.state.refresh_job_runner = coordinator

    if backend == 'memory':
        recovered_orphans = coordinator.recover_orphaned_jobs()
        if recovered_orphans > 0:
            logger.warning(
                'Recovered %s orphaned refresh jobs from previous process startup.',
                recovered_orphans,
            )
        scheduler_controller = get_scheduler_controller()
        app.state.scheduler = scheduler_controller
        if settings.SCHEDULER_ENABLED:
            scheduler_controller.start()

    yield

    if scheduler_controller is not None:
        if isinstance(scheduler_controller, MemorySchedulerController):
            scheduler_controller.shutdown()
        else:
            scheduler_controller.stop()
    if coordinator is not None:
        coordinator.stop()


app = FastAPI(
    title='Apuesta Value Betting API',
    version='1.0.0',
    lifespan=lifespan,
    docs_url='/docs' if settings.API_DOCS_ENABLED else None,
    redoc_url='/redoc' if settings.API_DOCS_ENABLED else None,
    openapi_url='/openapi.json' if settings.API_DOCS_ENABLED else None,
)
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=['GET', 'POST', 'OPTIONS'],
    allow_headers=['Authorization', 'Content-Type'],
)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=settings.ALLOWED_HOSTS,
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(config.router)
app.include_router(calendar.router)
app.include_router(tournaments.router)
app.include_router(admin.router)
app.include_router(traffic.admin_router)
app.include_router(traffic.internal_router)
app.include_router(manual_odds.router)
app.include_router(team_map.router)
app.include_router(match_analysis_v2.router)
app.include_router(user_bets.router)
