"""Lightweight internal scheduler for periodic data refresh.

Two independent cycles:
- Matches refresh (slow): fetches match calendar from football-data.org
- Odds refresh (fast): fetches odds from odds-api.io / the-odds-api.com
"""
from __future__ import annotations

import logging
import math
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from app.core.settings import Settings
from app.services.odds_polling_service import OddsPollingPlanner

logger = logging.getLogger(__name__)


class _CycleState:
    """Mutable state for a single scheduler cycle."""

    __slots__ = (
        'last_run_at',
        'next_run_at',
        'last_error',
        'runs_completed',
        'polling_tier',
        'backoff_active',
        'effective_interval_minutes',
        'last_selected_competitions',
        'last_event_budget',
        'last_reason',
        'cycles_skipped_idle',
        'cycles_skipped_fresh',
        'cycles_backoff_active',
        'last_events_deferred_budget',
        'last_odds_snapshots_inserted_total',
        'last_refresh_health_reasons',
    )

    def __init__(self) -> None:
        self.last_run_at: datetime | None = None
        self.next_run_at: datetime | None = None
        self.last_error: str | None = None
        self.runs_completed: int = 0
        self.polling_tier: str | None = None
        self.backoff_active: bool = False
        self.effective_interval_minutes: int | None = None
        self.last_selected_competitions: list[str] = []
        self.last_event_budget: int = 0
        self.last_reason: str | None = None
        self.cycles_skipped_idle: int = 0
        self.cycles_skipped_fresh: int = 0
        self.cycles_backoff_active: int = 0
        self.last_events_deferred_budget: int = 0
        self.last_odds_snapshots_inserted_total: int = 0
        self.last_refresh_health_reasons: list[str] = []

    def snapshot(self) -> dict[str, Any]:
        return {
            'last_run_at': self.last_run_at.isoformat() if self.last_run_at else None,
            'next_run_at': self.next_run_at.isoformat() if self.next_run_at else None,
            'last_error': self.last_error,
            'runs_completed': self.runs_completed,
            'polling_tier': self.polling_tier,
            'backoff_active': self.backoff_active,
            'effective_interval_minutes': self.effective_interval_minutes,
            'last_selected_competitions': list(self.last_selected_competitions),
            'last_event_budget': self.last_event_budget,
            'last_reason': self.last_reason,
            'cycles_skipped_idle': self.cycles_skipped_idle,
            'cycles_skipped_fresh': self.cycles_skipped_fresh,
            'cycles_backoff_active': self.cycles_backoff_active,
            'last_events_deferred_budget': self.last_events_deferred_budget,
            'last_odds_snapshots_inserted_total': self.last_odds_snapshots_inserted_total,
            'last_refresh_health_reasons': list(self.last_refresh_health_reasons),
        }


class RefreshScheduler:
    def __init__(self, settings: Settings, *, status_listener: Callable[[dict[str, Any]], None] | None = None) -> None:
        self._settings = settings
        self._matches_interval = max(60, settings.SCHEDULER_INTERVAL_MINUTES * 60)
        self._odds_interval = max(60, settings.SCHEDULER_ODDS_INTERVAL_MINUTES * 60)
        self._competitions = settings.scheduler_competitions_list
        self._markets = settings.scheduler_markets_list
        now_utc = datetime.now(timezone.utc)
        self._season = settings.refresh_season(competitions=self._competitions, now_utc=now_utc)
        self._stop_event = threading.Event()
        self._matches_thread: threading.Thread | None = None
        self._odds_thread: threading.Thread | None = None
        self._running = False
        self._matches = _CycleState()
        self._odds = _CycleState()
        self._status_listener = status_listener
        self._odds_planner = OddsPollingPlanner(settings)
        self._odds_backoff_level = 0
        self._odds_backoff_until: datetime | None = None
        self._odds_success_streak = 0
        self._odds_sparse_cooldown_until: datetime | None = None

    @property
    def running(self) -> bool:
        matches_alive = self._matches_thread is not None and self._matches_thread.is_alive()
        odds_alive = self._odds_thread is not None and self._odds_thread.is_alive()
        return self._running and (matches_alive or odds_alive)

    @property
    def status(self) -> dict[str, Any]:
        return {
            'running': self.running,
            'scope': {
                'competitions': self._competitions,
                'markets': self._markets,
                'season': self._season,
                'auto_refresh_on_start': bool(self._settings.AUTO_REFRESH_ON_START),
            },
            'matches': {
                'interval_minutes': self._matches_interval // 60,
                **self._matches.snapshot(),
            },
            'odds': {
                'interval_minutes': self._odds_interval // 60,
                **self._odds.snapshot(),
            },
        }

    def start(self) -> None:
        if self.running:
            return
        self._stop_event.clear()
        self._running = True

        self._matches_thread = threading.Thread(
            target=self._matches_loop, daemon=True, name='refresh-matches',
        )
        self._odds_thread = threading.Thread(
            target=self._odds_loop, daemon=True, name='refresh-odds',
        )
        self._matches_thread.start()
        self._odds_thread.start()
        logger.info(
            'RefreshScheduler started matches=%dm odds=%dm competitions=%s',
            self._matches_interval // 60,
            self._odds_interval // 60,
            self._competitions,
        )
        self._emit_status()

    def stop(self) -> None:
        self._running = False
        self._stop_event.set()
        for thread in (self._matches_thread, self._odds_thread):
            if thread and thread.is_alive():
                thread.join(timeout=5)
        self._matches_thread = None
        self._odds_thread = None
        logger.info('RefreshScheduler stopped')
        self._emit_status()

    def _matches_loop(self) -> None:
        self._cycle_loop(
            state=self._matches,
            interval_seconds=self._matches_interval,
            cycle_name='refresh-matches',
            refresh_fn=self._refresh_matches_once,
        )

    def _odds_loop(self) -> None:
        self._cycle_loop(
            state=self._odds,
            interval_seconds=self._odds_interval,
            cycle_name='refresh-odds',
            refresh_fn=self._refresh_odds_once,
        )

    def _refresh_matches_once(self) -> None:
        from app.database import SessionLocal
        from app.dependencies import get_ingest_service
        from app.schemas import RefreshRequest
        from app.services.admin_refresh_service import run_admin_refresh
        from app.services.user_bet_settlement_service import settle_pending_user_bets

        ingest_service = get_ingest_service()
        with SessionLocal() as db:
            run_admin_refresh(
                payload=RefreshRequest(
                    competitions=self._competitions,
                    season=self._season,
                    markets=self._markets,
                    refresh_matches=True,
                    refresh_xg=True,
                    refresh_odds=False,
                    persist_diagnostics=True,
                ),
                db=db,
                ingest_service=ingest_service,
            )
            settle_pending_user_bets(db)

    def _refresh_odds_once(self) -> int | None:
        from app.database import SessionLocal
        from app.dependencies import get_ingest_service
        from app.schemas import RefreshRequest
        from app.services.admin_refresh_service import run_admin_refresh
        from app.services.user_bet_settlement_service import settle_pending_user_bets

        ingest_service = get_ingest_service()
        now_utc = datetime.now(timezone.utc)
        if not self._settings.SMART_ODDS_POLLING_ENABLED:
            self._reset_odds_cycle_metadata()
            self._odds.polling_tier = 'warm'
            self._odds.effective_interval_minutes = max(1, math.ceil(self._odds_interval / 60))
            self._odds.last_selected_competitions = list(self._competitions)
            self._odds.last_event_budget = max(1, int(self._settings.ODDS_API_IO_MAX_EVENTS_PER_REFRESH))
            self._odds.last_reason = 'smart_polling_disabled'
            self._odds.last_events_deferred_budget = 0
            with SessionLocal() as db:
                result = run_admin_refresh(
                    payload=RefreshRequest(
                        competitions=self._competitions,
                        season=self._season,
                        markets=self._markets,
                        refresh_matches=False,
                        refresh_xg=False,
                        refresh_odds=True,
                        persist_diagnostics=True,
                    ),
                    db=db,
                    ingest_service=ingest_service,
                )
                settle_pending_user_bets(db)
            self._odds.last_odds_snapshots_inserted_total = result.refresh_health.odds_snapshots_inserted_total
            self._odds.last_refresh_health_reasons = list(result.refresh_health.critical_reasons)
            self._update_odds_runtime_state(result=result, completed_at=datetime.now(timezone.utc))
            return self._odds_interval

        with SessionLocal() as db:
            decision = self._odds_planner.plan(
                db,
                season=self._season,
                competitions=self._competitions,
                markets=self._markets,
                now_utc=now_utc,
                backoff_until=self._odds_backoff_until,
                sparse_cooldown_until=self._odds_sparse_cooldown_until,
                provider_rate_limited=ingest_service._odds_provider.rate_limited,
                provider_circuit_open=ingest_service._odds_provider.circuit_open,
            )
            self._apply_odds_decision(decision)
            if not decision.should_run:
                return decision.effective_interval_seconds

            result = run_admin_refresh(
                payload=RefreshRequest(
                    competitions=decision.competitions,
                    season=self._season,
                    markets=decision.markets,
                    refresh_matches=False,
                    refresh_xg=False,
                    refresh_odds=True,
                    persist_diagnostics=True,
                ),
                db=db,
                ingest_service=ingest_service,
                odds_max_events_override=decision.event_budget,
                odds_competition_priority=decision.competition_priority,
                odds_polling_tier=decision.tier,
                odds_polling_reason=decision.reason,
                odds_events_deferred_budget=decision.events_deferred_budget,
            )
            settle_pending_user_bets(db)

        completed_at = datetime.now(timezone.utc)
        self._odds.last_odds_snapshots_inserted_total = result.refresh_health.odds_snapshots_inserted_total
        self._odds.last_refresh_health_reasons = list(result.refresh_health.critical_reasons)
        self._update_odds_runtime_state(result=result, completed_at=completed_at)
        return self._effective_odds_interval_seconds(default_seconds=decision.effective_interval_seconds, now_utc=completed_at)

    def _cycle_loop(
        self,
        *,
        state: _CycleState,
        interval_seconds: int,
        cycle_name: str,
        refresh_fn: Callable[[], None],
    ) -> None:
        while not self._stop_event.is_set():
            state.next_run_at = None
            self._emit_status()

            completed_at = datetime.now(timezone.utc)
            next_interval_seconds = interval_seconds
            try:
                refresh_result = refresh_fn()
                if isinstance(refresh_result, (int, float)) and refresh_result > 0:
                    next_interval_seconds = int(refresh_result)
                completed_at = datetime.now(timezone.utc)
                state.last_error = None
                state.runs_completed += 1
                logger.info('%s cycle #%d completed', cycle_name, state.runs_completed)
            except Exception as exc:
                completed_at = datetime.now(timezone.utc)
                state.last_error = f'{exc.__class__.__name__}: {exc}'
                next_interval_seconds = interval_seconds
                logger.exception('%s cycle failed: %s', cycle_name, exc)

            state.last_run_at = completed_at
            if state.effective_interval_minutes is None:
                state.effective_interval_minutes = max(1, math.ceil(next_interval_seconds / 60))
            state.next_run_at = completed_at + timedelta(seconds=next_interval_seconds)
            self._emit_status()

            while not self._stop_event.is_set():
                remaining = (state.next_run_at - datetime.now(timezone.utc)).total_seconds()
                if remaining <= 0:
                    break
                if self._stop_event.wait(timeout=remaining):
                    break

        state.next_run_at = None
        self._emit_status()

    def _emit_status(self) -> None:
        if self._status_listener is None:
            return
        try:
            self._status_listener(self.status)
        except Exception:  # pragma: no cover - status listeners are runtime-only.
            logger.exception('RefreshScheduler status listener failed')

    def _reset_odds_cycle_metadata(self) -> None:
        self._odds.backoff_active = False
        self._odds.last_selected_competitions = []
        self._odds.last_event_budget = 0
        self._odds.last_reason = None
        self._odds.last_events_deferred_budget = 0
        self._odds.last_odds_snapshots_inserted_total = 0
        self._odds.last_refresh_health_reasons = []

    def _apply_odds_decision(self, decision) -> None:  # noqa: ANN001
        self._reset_odds_cycle_metadata()
        self._odds.polling_tier = decision.tier
        self._odds.backoff_active = bool(decision.backoff_active)
        self._odds.effective_interval_minutes = max(1, math.ceil(decision.effective_interval_seconds / 60))
        self._odds.last_selected_competitions = list(decision.competitions)
        self._odds.last_event_budget = int(decision.event_budget)
        self._odds.last_reason = decision.reason
        self._odds.last_events_deferred_budget = int(decision.events_deferred_budget)
        if decision.reason == 'no_upcoming_matches':
            self._odds.cycles_skipped_idle += 1
        elif decision.reason in {'odds_fresh', 'sparse_provider_cooldown'}:
            self._odds.cycles_skipped_fresh += 1
        if decision.backoff_active:
            self._odds.cycles_backoff_active += 1

    def _effective_odds_interval_seconds(self, *, default_seconds: int, now_utc: datetime) -> int:
        if self._odds_backoff_until is not None and self._odds_backoff_until > now_utc:
            return max(default_seconds, int((self._odds_backoff_until - now_utc).total_seconds()))
        return max(1, int(default_seconds))

    def _current_backoff_delay_seconds(self) -> int:
        multiplier = min(
            max(1, int(self._settings.SMART_ODDS_POLLING_BACKOFF_MAX_MULTIPLIER)),
            max(1, 2 ** max(0, self._odds_backoff_level - 1)),
        )
        return max(60, int(self._settings.SMART_ODDS_POLLING_BACKOFF_BASE_MINUTES) * 60 * multiplier)

    def _update_odds_runtime_state(self, *, result, completed_at: datetime) -> None:  # noqa: ANN001
        refresh_health = result.refresh_health
        had_rate_limit = bool(refresh_health.odds_rate_limited)
        had_provider_failure = bool(refresh_health.odds_provider_request_failure_count > 0)
        had_sparse_only = (
            refresh_health.odds_snapshots_inserted_total == 0
            and (
                refresh_health.odds_market_unavailable_count > 0
                or refresh_health.odds_bookmaker_empty_payload_count > 0
            )
            and not had_rate_limit
            and not had_provider_failure
        )

        if had_rate_limit or had_provider_failure:
            self._odds_backoff_level = min(
                max(1, int(self._settings.SMART_ODDS_POLLING_BACKOFF_MAX_MULTIPLIER)),
                self._odds_backoff_level + 1,
            )
            self._odds_success_streak = 0
            self._odds_backoff_until = completed_at + timedelta(seconds=self._current_backoff_delay_seconds())
            self._odds.backoff_active = True
        else:
            self._odds.backoff_active = False
            if self._odds_backoff_level > 0:
                self._odds_success_streak += 1
                if self._odds_success_streak >= max(
                    1,
                    int(self._settings.SMART_ODDS_POLLING_BACKOFF_SUCCESS_RECOVERY_RUNS),
                ):
                    self._odds_backoff_level = max(0, self._odds_backoff_level - 1)
                    self._odds_success_streak = 0
            if self._odds_backoff_level == 0:
                self._odds_backoff_until = None

        if had_sparse_only:
            self._odds_sparse_cooldown_until = completed_at + timedelta(
                minutes=max(1, int(self._settings.SMART_ODDS_POLLING_SPARSE_COOLDOWN_MINUTES))
            )
        elif refresh_health.odds_snapshots_inserted_total > 0:
            self._odds_sparse_cooldown_until = None
