from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.settings import Settings, get_settings
from app.models import Competition, Match, MatchStatus, OddsSnapshot, Season
from app.services.ingest_service import ODDS_SNAPSHOT_SOURCES

if TYPE_CHECKING:
    from collections.abc import Iterable


_DEFAULT_NON_BLOCKING_COMPETITIONS = {'CL'}


@dataclass(slots=True)
class CompetitionPollingSnapshot:
    competition: str
    tier_rank: int
    upcoming_matches: int = 0
    hot_matches: int = 0
    warm_matches: int = 0
    stale_matches: int = 0
    stale_hot_matches: int = 0
    stale_warm_matches: int = 0
    fresh_matches: int = 0
    last_snapshot_at: datetime | None = None


@dataclass(slots=True)
class OddsPollingDecision:
    should_run: bool
    tier: str
    reason: str
    competitions: list[str]
    markets: list[str]
    event_budget: int
    effective_interval_seconds: int
    competition_priority: dict[str, int] = field(default_factory=dict)
    events_deferred_budget: int = 0
    competitions_polled: int = 0
    backoff_active: bool = False
    snapshot_by_competition: dict[str, CompetitionPollingSnapshot] = field(default_factory=dict)


def _parse_csv_tokens(raw: str) -> list[str]:
    return [token.strip().upper() for token in str(raw or '').split(',') if token.strip()]


def _normalize_now(now_utc: datetime | None) -> datetime:
    if now_utc is None:
        return datetime.now(timezone.utc)
    return now_utc.astimezone(timezone.utc)


def _seconds_until(target: datetime | None, *, now_utc: datetime) -> int:
    if target is None:
        return 0
    return max(0, int((target - now_utc).total_seconds()))


def compute_odds_polling_decision(
    *,
    competitions: list[str],
    markets: list[str],
    snapshots: Iterable[CompetitionPollingSnapshot],
    settings: Settings | None = None,
    now_utc: datetime | None = None,
    backoff_until: datetime | None = None,
    sparse_cooldown_until: datetime | None = None,
    provider_rate_limited: bool = False,
    provider_circuit_open: bool = False,
) -> OddsPollingDecision:
    resolved_settings = settings or get_settings()
    now = _normalize_now(now_utc)
    non_blocking = set(_parse_csv_tokens(resolved_settings.SMART_ODDS_POLLING_NON_BLOCKING_COMPETITIONS)) or set(
        _DEFAULT_NON_BLOCKING_COMPETITIONS
    )

    idle_interval_seconds = max(60, int(resolved_settings.SMART_ODDS_POLLING_IDLE_INTERVAL_MINUTES) * 60)
    warm_interval_seconds = max(60, int(resolved_settings.SMART_ODDS_POLLING_WARM_INTERVAL_MINUTES) * 60)
    hot_interval_seconds = max(60, int(resolved_settings.SMART_ODDS_POLLING_HOT_INTERVAL_MINUTES) * 60)
    backoff_base_seconds = max(60, int(resolved_settings.SMART_ODDS_POLLING_BACKOFF_BASE_MINUTES) * 60)

    snapshot_map = {
        snapshot.competition.upper(): snapshot
        for snapshot in snapshots
    }
    ordered_competitions = [competition.strip().upper() for competition in competitions if competition and competition.strip()]
    for index, competition in enumerate(ordered_competitions):
        snapshot_map.setdefault(
            competition,
            CompetitionPollingSnapshot(
                competition=competition,
                tier_rank=1 if competition in non_blocking else 0,
            ),
        )

    all_snapshots = [snapshot_map[competition] for competition in ordered_competitions]
    total_upcoming = sum(snapshot.upcoming_matches for snapshot in all_snapshots)
    any_hot = any(snapshot.hot_matches > 0 for snapshot in all_snapshots)
    any_warm = any(snapshot.warm_matches > 0 or snapshot.hot_matches > 0 for snapshot in all_snapshots)

    if provider_rate_limited or provider_circuit_open or (backoff_until and backoff_until > now):
        remaining = _seconds_until(backoff_until, now_utc=now)
        effective_interval_seconds = max(backoff_base_seconds, remaining)
        total_stale = sum(snapshot.stale_matches for snapshot in all_snapshots)
        return OddsPollingDecision(
            should_run=False,
            tier='backoff',
            reason='backoff_active',
            competitions=[],
            markets=list(markets),
            event_budget=0,
            effective_interval_seconds=effective_interval_seconds,
            events_deferred_budget=total_stale,
            competitions_polled=0,
            backoff_active=True,
            snapshot_by_competition=snapshot_map,
        )

    if total_upcoming == 0:
        return OddsPollingDecision(
            should_run=False,
            tier='idle',
            reason='no_upcoming_matches',
            competitions=[],
            markets=list(markets),
            event_budget=0,
            effective_interval_seconds=idle_interval_seconds,
            competitions_polled=0,
            snapshot_by_competition=snapshot_map,
        )

    selected: list[str] = []
    selected_reason = 'odds_fresh'

    blocking_candidates = [snapshot for snapshot in all_snapshots if snapshot.competition not in non_blocking]
    non_blocking_candidates = [snapshot for snapshot in all_snapshots if snapshot.competition in non_blocking]

    blocking_hot = [snapshot.competition for snapshot in blocking_candidates if snapshot.stale_hot_matches > 0]
    if blocking_hot:
        selected = blocking_hot
        selected_reason = 'stale_blocking_hot'
    else:
        blocking_stale = [snapshot.competition for snapshot in blocking_candidates if snapshot.stale_matches > 0]
        if blocking_stale:
            selected = blocking_stale
            selected_reason = 'stale_blocking_warm'
        else:
            non_blocking_hot = [snapshot.competition for snapshot in non_blocking_candidates if snapshot.stale_hot_matches > 0]
            if non_blocking_hot:
                selected = non_blocking_hot
                selected_reason = 'stale_non_blocking_hot'
            elif not any(snapshot.upcoming_matches > 0 for snapshot in blocking_candidates):
                non_blocking_stale = [
                    snapshot.competition for snapshot in non_blocking_candidates if snapshot.stale_matches > 0
                ]
                if non_blocking_stale:
                    selected = non_blocking_stale
                    selected_reason = 'stale_non_blocking_warm'

    if sparse_cooldown_until and sparse_cooldown_until > now:
        has_selected_hot = any(snapshot_map[competition].stale_hot_matches > 0 for competition in selected)
        if not has_selected_hot:
            remaining = _seconds_until(sparse_cooldown_until, now_utc=now)
            return OddsPollingDecision(
                should_run=False,
                tier='warm' if any_warm else 'idle',
                reason='sparse_provider_cooldown',
                competitions=[],
                markets=list(markets),
                event_budget=0,
                effective_interval_seconds=max(warm_interval_seconds if any_warm else idle_interval_seconds, remaining),
                events_deferred_budget=sum(snapshot.stale_matches for snapshot in all_snapshots),
                competitions_polled=0,
                snapshot_by_competition=snapshot_map,
            )

    if not selected:
        has_blocking_hot = any(
            snapshot.hot_matches > 0 and snapshot.competition not in non_blocking
            for snapshot in all_snapshots
        )
        return OddsPollingDecision(
            should_run=False,
            tier='hot' if has_blocking_hot else 'warm' if any_warm else 'idle',
            reason='odds_fresh',
            competitions=[],
            markets=list(markets),
            event_budget=0,
            effective_interval_seconds=(
                hot_interval_seconds if has_blocking_hot else warm_interval_seconds if any_warm else idle_interval_seconds
            ),
            competitions_polled=0,
            snapshot_by_competition=snapshot_map,
        )

    selected_has_blocking = any(competition not in non_blocking for competition in selected)
    tier = (
        'hot'
        if selected_has_blocking and any(snapshot_map[competition].stale_hot_matches > 0 for competition in selected)
        else 'warm'
    )
    budget_cap = (
        max(1, int(resolved_settings.SMART_ODDS_POLLING_HOT_EVENT_BUDGET))
        if tier == 'hot'
        else max(1, int(resolved_settings.SMART_ODDS_POLLING_WARM_EVENT_BUDGET))
    )
    selected_stale_matches = sum(snapshot_map[competition].stale_matches for competition in selected)
    budget = max(
        1,
        min(
            max(1, int(resolved_settings.ODDS_API_IO_MAX_EVENTS_PER_REFRESH)),
            budget_cap,
            max(1, selected_stale_matches),
        ),
    )
    competition_priority = {competition: index for index, competition in enumerate(selected)}
    return OddsPollingDecision(
        should_run=True,
        tier=tier,
        reason=selected_reason,
        competitions=selected,
        markets=list(markets),
        event_budget=budget,
        effective_interval_seconds=hot_interval_seconds if tier == 'hot' else warm_interval_seconds,
        competition_priority=competition_priority,
        events_deferred_budget=max(0, selected_stale_matches - budget),
        competitions_polled=len(selected),
        snapshot_by_competition=snapshot_map,
    )


class OddsPollingPlanner:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._non_blocking_competitions = set(
            _parse_csv_tokens(self._settings.SMART_ODDS_POLLING_NON_BLOCKING_COMPETITIONS)
        ) or set(_DEFAULT_NON_BLOCKING_COMPETITIONS)
        self._api_bookmakers = [
            token.strip().lower()
            for token in str(self._settings.ODDS_API_IO_BOOKMAKERS or '').split(',')
            if token.strip()
        ]

    def plan(
        self,
        db: Session,
        *,
        season: int,
        competitions: list[str],
        markets: list[str],
        now_utc: datetime | None = None,
        backoff_until: datetime | None = None,
        sparse_cooldown_until: datetime | None = None,
        provider_rate_limited: bool = False,
        provider_circuit_open: bool = False,
    ) -> OddsPollingDecision:
        now = _normalize_now(now_utc)
        snapshots = self._build_competition_snapshots(
            db,
            season=season,
            competitions=competitions,
            now_utc=now,
        )
        return compute_odds_polling_decision(
            competitions=competitions,
            markets=markets,
            snapshots=snapshots,
            settings=self._settings,
            now_utc=now,
            backoff_until=backoff_until,
            sparse_cooldown_until=sparse_cooldown_until,
            provider_rate_limited=provider_rate_limited,
            provider_circuit_open=provider_circuit_open,
        )

    def _build_competition_snapshots(
        self,
        db: Session,
        *,
        season: int,
        competitions: list[str],
        now_utc: datetime,
    ) -> list[CompetitionPollingSnapshot]:
        competition_codes = [competition.strip().upper() for competition in competitions if competition and competition.strip()]
        idle_horizon = now_utc + timedelta(hours=max(1, int(self._settings.SMART_ODDS_POLLING_IDLE_HORIZON_HOURS)))
        hot_window_hours = max(1, int(self._settings.SMART_ODDS_POLLING_HOT_WINDOW_HOURS))
        warm_window_hours = max(hot_window_hours, int(self._settings.SMART_ODDS_POLLING_WARM_WINDOW_HOURS))
        hot_fresh_delta = timedelta(minutes=max(1, int(self._settings.SMART_ODDS_POLLING_FRESH_HOT_MINUTES)))
        warm_fresh_delta = timedelta(minutes=max(1, int(self._settings.SMART_ODDS_POLLING_FRESH_WARM_MINUTES)))
        idle_fresh_delta = timedelta(minutes=max(1, int(self._settings.SMART_ODDS_POLLING_FRESH_IDLE_MINUTES)))
        non_blocking_fresh_delta = timedelta(
            minutes=max(1, int(self._settings.SMART_ODDS_POLLING_FRESH_NON_BLOCKING_MINUTES))
        )

        snapshots_by_competition = {
            competition: CompetitionPollingSnapshot(
                competition=competition,
                tier_rank=1 if competition in self._non_blocking_competitions else 0,
            )
            for competition in competition_codes
        }
        if not competition_codes:
            return []

        match_rows = db.execute(
            select(Match.id, Match.kickoff_utc, Competition.code)
            .select_from(Match)
            .join(Competition, Competition.id == Match.competition_id)
            .join(Season, Season.id == Match.season_id)
            .where(
                Competition.code.in_(competition_codes),
                Season.year_start == season,
                Match.status == MatchStatus.SCHEDULED,
                Match.kickoff_utc >= now_utc,
                Match.kickoff_utc <= idle_horizon,
            )
            .order_by(Match.kickoff_utc.asc())
        ).all()

        if not match_rows:
            return [snapshots_by_competition[competition] for competition in competition_codes]

        match_ids = [int(row.id) for row in match_rows]
        latest_snapshot_rows = db.execute(
            select(OddsSnapshot.match_id, func.max(OddsSnapshot.captured_at).label('last_snapshot_at'))
            .where(
                OddsSnapshot.match_id.in_(match_ids),
                OddsSnapshot.source.in_(ODDS_SNAPSHOT_SOURCES),
                OddsSnapshot.bookmaker.in_(self._api_bookmakers),
            )
            .group_by(OddsSnapshot.match_id)
        ).all()
        latest_snapshot_by_match_id = {
            int(row.match_id): row.last_snapshot_at.astimezone(timezone.utc) if row.last_snapshot_at is not None else None
            for row in latest_snapshot_rows
        }

        for row in match_rows:
            competition_code = str(row.code).strip().upper()
            snapshot = snapshots_by_competition[competition_code]
            kickoff_utc = row.kickoff_utc.astimezone(timezone.utc)
            hours_to_kickoff = max(0.0, (kickoff_utc - now_utc).total_seconds() / 3600.0)
            latest_snapshot_at = latest_snapshot_by_match_id.get(int(row.id))

            snapshot.upcoming_matches += 1
            if hours_to_kickoff <= hot_window_hours:
                snapshot.hot_matches += 1
                freshness_delta = hot_fresh_delta
            elif hours_to_kickoff <= warm_window_hours:
                snapshot.warm_matches += 1
                freshness_delta = warm_fresh_delta
            else:
                freshness_delta = idle_fresh_delta

            if competition_code in self._non_blocking_competitions and hours_to_kickoff > hot_window_hours:
                freshness_delta = max(freshness_delta, non_blocking_fresh_delta)

            is_fresh = latest_snapshot_at is not None and latest_snapshot_at >= (now_utc - freshness_delta)
            if is_fresh:
                snapshot.fresh_matches += 1
            else:
                snapshot.stale_matches += 1
                if hours_to_kickoff <= hot_window_hours:
                    snapshot.stale_hot_matches += 1
                elif hours_to_kickoff <= warm_window_hours:
                    snapshot.stale_warm_matches += 1

            if latest_snapshot_at is not None and (
                snapshot.last_snapshot_at is None or latest_snapshot_at > snapshot.last_snapshot_at
            ):
                snapshot.last_snapshot_at = latest_snapshot_at

        return [snapshots_by_competition[competition] for competition in competition_codes]


__all__ = [
    'CompetitionPollingSnapshot',
    'OddsPollingDecision',
    'OddsPollingPlanner',
    'compute_odds_polling_decision',
]
