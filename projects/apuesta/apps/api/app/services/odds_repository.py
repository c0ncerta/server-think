"""Unified odds data access layer.

Consolidates the 4 duplicated odds-fetching patterns from valuebet_service
into a single repository with consistent manual-priority logic.

Business rule: manual odds ALWAYS take priority over API snapshot odds
for the same (match, market, selection, bookmaker) combination.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import OddsManual, OddsSnapshot

_ODDS_SOURCE_PRIORITY = {
    'odds-api.io': 3,
    'the-odds-api.com': 2,
    'oddspapi.com': 1,
}


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class OddsPair:
    """Over/Under odds pair for a single match+market."""
    odd_over: float
    odd_under: float
    source: Literal['manual', 'api']
    bookmaker: str
    captured_at: datetime | None = None


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _pair_captured_at(ts_a: datetime | None, ts_b: datetime | None) -> datetime | None:
    """Use the oldest side timestamp for conservative freshness checks."""
    if ts_a and ts_b:
        return ts_a if ts_a <= ts_b else ts_b
    return ts_a or ts_b


def _latest_manual_by_key(
    db: Session,
    match_ids: list[int],
    *,
    market_key: str | None = None,
    line: float | None = None,
) -> dict[tuple[int, str, str], tuple[float, datetime | None]]:
    """Fetch latest manual odds keyed by (match_id, market_key, selection).

    If market_key/line are None, fetches across all markets.
    """
    stmt = select(OddsManual).where(OddsManual.match_id.in_(match_ids))
    if market_key is not None:
        stmt = stmt.where(
            func.lower(OddsManual.bookmaker) == 'winamax_es',
            OddsManual.market_key == market_key,
        )
        if line is not None:
            stmt = stmt.where(OddsManual.line == line)
    stmt = stmt.order_by(
        OddsManual.match_id,
        OddsManual.market_key,
        OddsManual.selection,
        OddsManual.entered_at.desc(),
    )

    seen: set[tuple[int, str, str]] = set()
    result: dict[tuple[int, str, str], tuple[float, datetime | None]] = {}
    for row in db.scalars(stmt).all():
        key = (row.match_id, row.market_key, row.selection)
        if key not in seen:
            seen.add(key)
            result[key] = (float(row.odds_decimal), row.entered_at)
    return result


def _latest_snapshot_by_key(
    db: Session,
    match_ids: list[int],
    bookmaker: str,
    *,
    market_key: str | None = None,
    line: float | None = None,
) -> dict[tuple[int, str, str], tuple[float, datetime | None]]:
    """Fetch latest API snapshot odds keyed by (match_id, market_key, selection).

    If market_key/line are None, fetches across all markets for this bookmaker.
    """
    stmt = select(OddsSnapshot).where(
        OddsSnapshot.match_id.in_(match_ids),
        OddsSnapshot.bookmaker == bookmaker,
    )
    if market_key is not None:
        stmt = stmt.where(OddsSnapshot.market_key == market_key)
        if line is not None:
            stmt = stmt.where(OddsSnapshot.line == line)
    stmt = stmt.order_by(
        OddsSnapshot.match_id,
        OddsSnapshot.market_key,
        OddsSnapshot.selection,
        OddsSnapshot.captured_at.desc(),
        case(
            *(
                (OddsSnapshot.source == source, priority)
                for source, priority in _ODDS_SOURCE_PRIORITY.items()
            ),
            else_=0,
        ).desc(),
        OddsSnapshot.id.desc(),
    )

    seen: set[tuple[int, str, str]] = set()
    result: dict[tuple[int, str, str], tuple[float, datetime | None]] = {}
    for row in db.scalars(stmt).all():
        key = (row.match_id, row.market_key, row.selection)
        if key not in seen:
            seen.add(key)
            result[key] = (float(row.odds_decimal), row.captured_at)
    return result


# ---------------------------------------------------------------------------
# Public API — OddsRepository
# ---------------------------------------------------------------------------

class OddsRepository:
    """Unified odds data access with manual-priority logic."""

    def __init__(self, db: Session) -> None:
        self._db = db

    # ----- OU pair for single market (batch) -----

    def get_ou_pairs_batch(
        self,
        match_ids: list[int],
        requested_bookmaker: str,
        market_key: str,
        line: float,
    ) -> dict[int, OddsPair]:
        """Fetch latest Over/Under odds pairs for multiple matches.

        Manual odds take priority. Returns {match_id: OddsPair}.
        """
        if not match_ids:
            return {}

        results: dict[int, OddsPair] = {}

        # 1. Manual odds (highest priority)
        manual = _latest_manual_by_key(self._db, match_ids, market_key=market_key, line=line)
        for mid in match_ids:
            over_entry = manual.get((mid, market_key, 'OVER'))
            under_entry = manual.get((mid, market_key, 'UNDER'))
            if over_entry and under_entry:
                results[mid] = OddsPair(
                    odd_over=over_entry[0],
                    odd_under=under_entry[0],
                    source='manual',
                    bookmaker='winamax_es',
                    captured_at=_pair_captured_at(over_entry[1], under_entry[1]),
                )

        # 2. API snapshots (fill gaps)
        remaining = [mid for mid in match_ids if mid not in results]
        if remaining and requested_bookmaker:
            snap = _latest_snapshot_by_key(
                self._db, remaining, requested_bookmaker,
                market_key=market_key, line=line,
            )
            for mid in remaining:
                over_entry = snap.get((mid, market_key, 'OVER'))
                under_entry = snap.get((mid, market_key, 'UNDER'))
                if over_entry and under_entry:
                    results[mid] = OddsPair(
                        odd_over=over_entry[0],
                        odd_under=under_entry[0],
                        source='api',
                        bookmaker=requested_bookmaker,
                        captured_at=_pair_captured_at(over_entry[1], under_entry[1]),
                    )

        return results

    # ----- Previous (penultimate) odds for CLV proxy -----

    def get_previous_odds_batch(
        self,
        match_ids: list[int],
        bookmaker: str,
        market_key: str,
        line: float,
    ) -> dict[tuple[int, str], float]:
        """Return previous (penultimate) snapshot odds by (match_id, selection).

        Used for CLV proxy calculation: compare entry odds vs previous snapshot.
        """
        if not match_ids:
            return {}

        rows = list(self._db.scalars(
            select(OddsSnapshot)
            .where(
                OddsSnapshot.match_id.in_(match_ids),
                OddsSnapshot.bookmaker == bookmaker,
                OddsSnapshot.market_key == market_key,
                OddsSnapshot.line == line,
            )
            .order_by(
                OddsSnapshot.match_id,
                OddsSnapshot.selection,
                OddsSnapshot.captured_at.desc(),
                case(
                    *(
                        (OddsSnapshot.source == source, priority)
                        for source, priority in _ODDS_SOURCE_PRIORITY.items()
                    ),
                    else_=0,
                ).desc(),
                OddsSnapshot.id.desc(),
            )
        ).all())

        latest_seen: set[tuple[int, str]] = set()
        previous: dict[tuple[int, str], float] = {}

        for row in rows:
            key = (row.match_id, row.selection)
            if key not in latest_seen:
                latest_seen.add(key)
                continue
            if key not in previous:
                previous[key] = float(row.odds_decimal)

        return previous

    # ----- All markets for a match (multi-market analysis) -----

    def get_all_latest_odds(
        self,
        match_ids: list[int],
        requested_bookmaker: str,
    ) -> dict[int, dict[tuple[str, str], float]]:
        """Fetch ALL latest odds for multiple matches across all markets.

        Manual odds take priority over API for the same (match, market, selection).
        Returns: {match_id: {(market_key, selection): odds_decimal}}
        """
        if not match_ids:
            return {}

        results: dict[int, dict[tuple[str, str], float]] = {mid: {} for mid in match_ids}

        # 1. Manual odds (highest priority, all markets)
        manual = _latest_manual_by_key(self._db, match_ids)
        for (mid, mkt, sel), (odds, _ts) in manual.items():
            results[mid][(mkt, sel)] = odds

        # 2. API snapshots (fill gaps only)
        snap = _latest_snapshot_by_key(self._db, match_ids, requested_bookmaker)
        for (mid, mkt, sel), (odds, _ts) in snap.items():
            if (mkt, sel) not in results[mid]:
                results[mid][(mkt, sel)] = odds

        return results

    # ----- Single match OU pair (legacy, kept for backward compat) -----

    def get_ou_pair(
        self,
        match_id: int,
        requested_bookmaker: str,
        market_key: str,
        line: float = 2.5,
    ) -> OddsPair | None:
        """Fetch latest Over/Under pair for a single match."""
        batch = self.get_ou_pairs_batch([match_id], requested_bookmaker, market_key, line)
        return batch.get(match_id)
