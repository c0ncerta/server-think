from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

from app.core.settings import Settings
from app.models import Match, MatchStatus
from app.services.modeling_service import (
    TeamForm,
    _resolve_forms_enhanced,
    compute_full_probabilities_enhanced,
    compute_match_probabilities,
    compute_team_lambdas,
    rolling_xg,
)
from app.services.models.poisson_model import PoissonModel


class _ScalarResult:
    def __init__(self, rows: list[Match]) -> None:
        self._rows = rows

    def all(self) -> list[Match]:
        return self._rows


class _CaptureDB:
    def __init__(self) -> None:
        self.stmt = None

    def scalars(self, stmt):  # noqa: ANN001
        self.stmt = stmt
        return _ScalarResult([])


def _make_match() -> Match:
    return Match(
        id=1,
        external_id='match-1',
        competition_id=2001,
        season_id=1,
        kickoff_utc=datetime(2026, 3, 18, 20, 0, tzinfo=timezone.utc),
        status=MatchStatus.SCHEDULED,
        matchday=1,
        home_team_id=11,
        away_team_id=22,
        source='football-data',
        last_synced_at=datetime(2026, 3, 18, 10, 0, tzinfo=timezone.utc),
    )


def test_rolling_xg_query_scopes_to_competition() -> None:
    db = _CaptureDB()

    rolling_xg(
        db,  # type: ignore[arg-type]
        team_id=11,
        cutoff_dt=datetime(2026, 3, 18, 20, 0, tzinfo=timezone.utc),
        competition_id=2001,
    )

    compiled = str(db.stmt.compile(compile_kwargs={'literal_binds': True}))
    assert 'matches.competition_id = 2001' in compiled


def test_compute_full_probabilities_enhanced_passes_competition_to_rolling_xg() -> None:
    match = _make_match()
    settings = Settings()
    seen_calls: list[tuple[int, int | None]] = []

    def _fake_rolling_xg(*args, competition_id: int | None = None, **_kwargs) -> TeamForm:
        team_id = int(args[1])
        seen_calls.append((team_id, competition_id))
        return TeamForm(xgf_roll=1.4, xga_roll=1.1, sample_size=8)

    with (
        patch('app.services.modeling_service.rolling_xg', side_effect=_fake_rolling_xg),
        patch('app.services.modeling_service._build_team_mapping_confidence_cache', return_value={11: 1.0, 22: 1.0}),
        patch('app.services.modeling_service.get_league_avg_total_xg', return_value=2.4),
        patch('app.services.modeling_service.get_league_avg_xg_split', return_value=(1.2, 1.2)),
        patch('app.services.modeling_service.get_model', return_value=PoissonModel()),
    ):
        result = compute_full_probabilities_enhanced(object(), match, settings)

    assert result is not None
    assert seen_calls == [(11, 2001), (22, 2001)]


def test_resolve_forms_enhanced_applies_strong_competition_shrinkage_below_four_matches() -> None:
    match = _make_match()
    settings = Settings()
    team_forms = {
        11: TeamForm(xgf_roll=2.4, xga_roll=2.0, sample_size=1),
        22: TeamForm(xgf_roll=2.1, xga_roll=1.8, sample_size=2),
    }

    def _fake_rolling_xg(*args, **_kwargs) -> TeamForm:
        team_id = int(args[1])
        return team_forms[team_id]

    with (
        patch('app.services.modeling_service.rolling_xg', side_effect=_fake_rolling_xg),
        patch('app.services.modeling_service.get_league_avg_total_xg', return_value=2.4),
        patch('app.services.modeling_service.get_league_avg_xg_split', return_value=(1.2, 1.2)),
    ):
        result = _resolve_forms_enhanced(
            object(),  # type: ignore[arg-type]
            match,
            settings,
            mapping_confidence_cache={11: 1.0, 22: 1.0},
        )

    assert result is not None
    home_form, away_form, basis, quality = result
    assert abs(home_form.xgf_roll - 1.68) < 1e-6
    assert abs(home_form.xga_roll - 1.52) < 1e-6
    assert abs(away_form.xgf_roll - 1.74) < 1e-6
    assert abs(away_form.xga_roll - 1.56) < 1e-6
    assert basis == 'rolling_xg_shrunk'
    assert quality.shrinkage_applied is True


def test_competition_shrinkage_reduces_over_4_5_probability_for_sparse_ucl_sample() -> None:
    match = _make_match()
    settings = Settings()
    raw_home = TeamForm(xgf_roll=2.4, xga_roll=2.0, sample_size=1)
    raw_away = TeamForm(xgf_roll=2.1, xga_roll=1.8, sample_size=2)

    def _fake_rolling_xg(*args, **_kwargs) -> TeamForm:
        team_id = int(args[1])
        return raw_home if team_id == 11 else raw_away

    baseline_lh, baseline_la = compute_team_lambdas(raw_home, raw_away, home_adv=settings.HOME_ADV)
    baseline = compute_match_probabilities(baseline_lh, baseline_la, basis='baseline')

    with (
        patch('app.services.modeling_service.rolling_xg', side_effect=_fake_rolling_xg),
        patch('app.services.modeling_service._build_team_mapping_confidence_cache', return_value={11: 1.0, 22: 1.0}),
        patch('app.services.modeling_service.get_league_avg_total_xg', return_value=2.4),
        patch('app.services.modeling_service.get_league_avg_xg_split', return_value=(1.2, 1.2)),
        patch('app.services.modeling_service.get_model', return_value=PoissonModel()),
    ):
        result = compute_full_probabilities_enhanced(object(), match, settings)

    assert result is not None
    probs, quality = result
    assert quality.shrinkage_applied is True
    assert 4.5 in probs.ou
    assert probs.ou[4.5].p_over < baseline.ou[4.5].p_over
