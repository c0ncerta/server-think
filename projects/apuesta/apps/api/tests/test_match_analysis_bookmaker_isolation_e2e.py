from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Literal
from unittest.mock import patch

from app.models import Match, MatchStatus
from app.routers.match_analysis_v2 import get_match_analysis
from app.schemas import BookmakerKey, CompetitionCode
from app.services.common import MatchProbabilities, OUProbs
from app.services.models.base import DataQualityInfo
from app.services.pricing_service import BookmakerOddsInfo


class _DummyResult:
    def __init__(self, rows: list[object]) -> None:
        self._rows = rows

    def all(self) -> list[object]:
        return self._rows


class _DummyDB:
    def __init__(self, rows: list[object], bankroll_units: float = 100.0) -> None:
        self._rows = rows
        self._bankroll_units = bankroll_units

    def execute(self, _stmt: object) -> _DummyResult:
        return _DummyResult(self._rows)

    def scalar(self, _stmt: object) -> float:
        return self._bankroll_units


def _book(
    bookmaker: str,
    odds: float,
    *,
    source: Literal["api", "manual"] = "api",
    captured_at: datetime,
) -> BookmakerOddsInfo:
    return BookmakerOddsInfo(
        bookmaker=bookmaker,
        odds=odds,
        captured_at=captured_at,
        source=source,
    )


def _build_probs() -> MatchProbabilities:
    return MatchProbabilities(
        lambda_home=1.45,
        lambda_away=1.10,
        lambda_total=2.55,
        basis="xg",
        p_home=0.48,
        p_draw=0.27,
        p_away=0.25,
        p_btts_yes=0.54,
        p_btts_no=0.46,
        p_home_draw=0.75,
        p_draw_away=0.52,
        p_home_away=0.73,
        p_home_win_to_nil=0.19,
        p_away_win_to_nil=0.11,
        ou={
            2.5: OUProbs(line=2.5, p_over=0.56, p_under=0.44),
        },
    )


def _build_quality() -> DataQualityInfo:
    return DataQualityInfo(
        sample_home=10,
        sample_away=9,
        sample_min=9,
        has_xg=True,
        shrinkage_applied=False,
        quality_score=0.86,
        mapping_confidence=0.95,
        source_completeness=0.92,
        xg_fallback_applied=False,
        goal_feature_quality="FULL_XG",
    )


def test_match_analysis_bookmaker_isolation_e2e() -> None:
    now = datetime(2026, 3, 11, 12, 0, tzinfo=timezone.utc)
    kickoff = now + timedelta(hours=8)
    match = Match(
        id=91,
        external_id="fd-91",
        competition_id=1,
        season_id=1,
        kickoff_utc=kickoff,
        status=MatchStatus.SCHEDULED,
        matchday=27,
        home_team_id=1001,
        away_team_id=1002,
        source="football-data",
        last_synced_at=now,
    )
    row = SimpleNamespace(
        Match=match,
        home_name="RCD Espanyol",
        away_name="FC Barcelona",
        competition_code="PD",
    )
    db = _DummyDB(rows=[row], bankroll_units=250.0)

    odds_map = {
        91: {
            ("OU_2_5", "OVER"): [
                _book("stake", 2.04, source="api", captured_at=now - timedelta(minutes=10)),
                _book("winamax_es", 2.28, source="manual", captured_at=now - timedelta(minutes=5)),
            ],
            ("OU_2_5", "UNDER"): [
                _book("stake", 1.80, source="api", captured_at=now - timedelta(minutes=10)),
                _book("winamax_es", 1.70, source="manual", captured_at=now - timedelta(minutes=5)),
            ],
        }
    }
    probs_map = {91: (_build_probs(), _build_quality())}

    with (
        patch("app.routers.match_analysis_v2.compute_full_probabilities_enhanced_batch", return_value=probs_map),
        patch("app.routers.match_analysis_v2.get_all_bookmaker_odds_for_matches", return_value=odds_map),
    ):
        response = get_match_analysis(
            competition=CompetitionCode.PD,
            bookmaker=BookmakerKey.stake,
            from_dt=now,
            to_dt=now + timedelta(days=2),
            db=db,  # type: ignore[arg-type]
        )

    assert len(response.matches) == 1
    item = response.matches[0]
    assert item.odds_availability.status == "available"
    priced_items = [*item.opportunities, *item.skipped_opportunities]
    assert priced_items

    ou_rows = [entry for entry in priced_items if entry.market == "OU_2_5"]
    assert len(ou_rows) == 2
    for entry in ou_rows:
        assert entry.pricing.best_bookmaker == "stake"
        assert entry.pricing.manual_bookmakers == 0
        assert entry.pricing.api_bookmakers == 1
        assert entry.pricing.odds_source_mix == "api_only"


def test_match_analysis_returns_positive_stake_when_bankroll_exists() -> None:
    now = datetime(2026, 3, 11, 12, 0, tzinfo=timezone.utc)
    kickoff = now + timedelta(hours=8)
    match = Match(
        id=92,
        external_id="fd-92",
        competition_id=1,
        season_id=1,
        kickoff_utc=kickoff,
        status=MatchStatus.SCHEDULED,
        matchday=27,
        home_team_id=1003,
        away_team_id=1004,
        source="football-data",
        last_synced_at=now,
    )
    row = SimpleNamespace(
        Match=match,
        home_name="Arsenal",
        away_name="PSV",
        competition_code="CL",
    )
    db = _DummyDB(rows=[row], bankroll_units=100.0)

    odds_map = {
        92: {
            ("OU_2_5", "OVER"): [
                _book("stake", 2.04, source="api", captured_at=now - timedelta(minutes=10)),
            ],
            ("OU_2_5", "UNDER"): [
                _book("stake", 1.80, source="api", captured_at=now - timedelta(minutes=10)),
            ],
        }
    }
    probs_map = {92: (_build_probs(), _build_quality())}

    with (
        patch("app.routers.match_analysis_v2.compute_full_probabilities_enhanced_batch", return_value=probs_map),
        patch("app.routers.match_analysis_v2.get_all_bookmaker_odds_for_matches", return_value=odds_map),
    ):
        response = get_match_analysis(
            competition=CompetitionCode.CL,
            bookmaker=BookmakerKey.stake,
            from_dt=now,
            to_dt=now + timedelta(days=2),
            db=db,  # type: ignore[arg-type]
        )

    assert response.matches
    assert response.matches[0].odds_availability.status == "available"
    priced_items = [*response.matches[0].opportunities, *response.matches[0].skipped_opportunities]
    assert any(item.risk.stake_units > 0 for item in priced_items)
