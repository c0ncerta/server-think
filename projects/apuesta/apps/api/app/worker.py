from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from app.core.settings import get_settings
from app.database import SessionLocal
from app.services.refresh_job_service import RedisRefreshJobCoordinator, RefreshWorker
from app.services.runtime_registry import get_refresh_job_coordinator, get_scheduler_controller
from app.services.scheduler_runtime import RedisSchedulerController, WorkerSchedulerManager

logger = logging.getLogger(__name__)


def _startup_refresh() -> None:
    from app.dependencies import get_ingest_service
    from app.schemas import RefreshRequest
    from app.services.admin_refresh_service import run_admin_refresh

    settings = get_settings()
    competitions = settings.scheduler_competitions_list
    markets = settings.scheduler_markets_list
    now_utc = datetime.now(timezone.utc)
    season = settings.refresh_season(competitions=competitions, now_utc=now_utc)

    ingest_service = get_ingest_service()
    with SessionLocal() as db:
        run_admin_refresh(
            payload=RefreshRequest(
                competitions=competitions,
                season=season,
                markets=markets,
                refresh_matches=True,
                refresh_xg=True,
                refresh_odds=True,
                persist_diagnostics=True,
            ),
            db=db,
            ingest_service=ingest_service,
        )
        from app.services.user_bet_settlement_service import settle_pending_user_bets

        settle_pending_user_bets(db)
    logger.info('AUTO_REFRESH_ON_START completed competitions=%s season=%s', competitions, season)


def main() -> None:
    settings = get_settings()
    coordinator = get_refresh_job_coordinator()
    if not isinstance(coordinator, RedisRefreshJobCoordinator):
        raise RuntimeError('The dedicated refresh worker requires REFRESH_JOB_BACKEND=redis.')

    scheduler_controller = get_scheduler_controller()
    if not isinstance(scheduler_controller, RedisSchedulerController):
        raise RuntimeError('The dedicated refresh worker requires Redis-backed scheduler control.')

    worker = RefreshWorker(coordinator)
    scheduler_manager = WorkerSchedulerManager(scheduler_controller, settings)

    should_run_startup_refresh = settings.AUTO_REFRESH_ON_START and not settings.SCHEDULER_ENABLED
    if should_run_startup_refresh:
        try:
            _startup_refresh()
        except Exception as exc:  # pragma: no cover - startup runtime behavior.
            logger.exception('AUTO_REFRESH_ON_START failed in worker: %s', exc)

    logger.info('Refresh worker starting with redis-backed coordination.')
    try:
        while True:
            scheduler_manager.sync()
            worker.poll_once(timeout_seconds=max(1, int(settings.SCHEDULER_CONTROL_POLL_SECONDS)))
            time.sleep(max(0.1, float(settings.SCHEDULER_CONTROL_POLL_SECONDS)))
    except KeyboardInterrupt:  # pragma: no cover - interactive shutdown.
        logger.info('Refresh worker interrupted, shutting down.')
    finally:
        scheduler_manager.stop()
        worker.stop()


if __name__ == '__main__':  # pragma: no cover - module entrypoint.
    main()
