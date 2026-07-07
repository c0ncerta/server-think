from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.settings import Settings
from app.models import Match, MatchStatus, TeamMap
from app.services.common import (  # noqa: F401 — re-exported for backward compat
    MatchProbabilities,
    OUProbs,
    poisson_pmf,
)
from app.services.models.base import DataQualityInfo, compute_data_quality_score, goal_feature_quality_marker
from app.services.models.registry import get_model

MAX_GOALS = 10
_MAPPING_SOURCES = ('football-data', 'odds-api')
_COMPETITION_MIN_SAMPLE = 4
_COMPETITION_STRONG_SHRINKAGE = 0.8


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class TeamForm:
    xgf_roll: float
    xga_roll: float
    sample_size: int


@dataclass(slots=True)
class ModelingResult:
    """Legacy single-market result (kept for backward compatibility)."""
    p_over: float
    p_under: float
    basis: str


# Backward-compat alias for internal use
_poisson_pmf = poisson_pmf


def compute_score_matrix(lambda_home: float, lambda_away: float) -> list[list[float]]:
    """Compute independent bivariate Poisson probability matrix.

    matrix[i][j] = P(home scores i goals AND away scores j goals).
    """
    n = MAX_GOALS + 1
    return [
        [_poisson_pmf(i, lambda_home) * _poisson_pmf(j, lambda_away) for j in range(n)]
        for i in range(n)
    ]


def compute_match_probabilities(
    lambda_home: float,
    lambda_away: float,
    basis: str,
    ou_lines: tuple[float, ...] = (0.5, 1.5, 2.5, 3.5, 4.5),
) -> MatchProbabilities:
    """Derive ALL market probabilities from per-team lambdas via score matrix."""
    matrix = compute_score_matrix(lambda_home, lambda_away)
    n = len(matrix)

    # 1X2 -------------------------------------------------------------------
    p_home = sum(matrix[i][j] for i in range(n) for j in range(n) if i > j)
    p_draw = sum(matrix[i][i] for i in range(n))
    p_away = max(0.0, 1.0 - p_home - p_draw)

    # BTTS ------------------------------------------------------------------
    p_btts_yes = sum(matrix[i][j] for i in range(1, n) for j in range(1, n))

    # Double Chance ----------------------------------------------------------
    p_home_draw = p_home + p_draw
    p_draw_away = p_draw + p_away
    p_home_away = p_home + p_away

    # Win to Nil -------------------------------------------------------------
    p_home_win_to_nil = sum(matrix[i][0] for i in range(1, n))
    p_away_win_to_nil = sum(matrix[0][j] for j in range(1, n))

    # Over/Under for each line ----------------------------------------------
    ou: dict[float, OUProbs] = {}
    for line in ou_lines:
        p_over = sum(matrix[i][j] for i in range(n) for j in range(n) if (i + j) > line)
        ou[line] = OUProbs(line=line, p_over=p_over, p_under=1.0 - p_over)

    return MatchProbabilities(
        lambda_home=lambda_home,
        lambda_away=lambda_away,
        lambda_total=lambda_home + lambda_away,
        basis=basis,
        p_home=p_home,
        p_draw=p_draw,
        p_away=p_away,
        p_btts_yes=p_btts_yes,
        p_btts_no=1.0 - p_btts_yes,
        p_home_draw=p_home_draw,
        p_draw_away=p_draw_away,
        p_home_away=p_home_away,
        p_home_win_to_nil=p_home_win_to_nil,
        p_away_win_to_nil=p_away_win_to_nil,
        ou=ou,
        score_matrix=matrix,
    )


# Legacy single-line helpers (kept for backward compat) --------------------

def compute_lambda_total(home_form: TeamForm, away_form: TeamForm, *, home_adv: float = 1.05) -> float:
    home_expectation = max(0.1, (home_form.xgf_roll + away_form.xga_roll) / 2) * home_adv
    away_expectation = max(0.1, (away_form.xgf_roll + home_form.xga_roll) / 2) / home_adv
    return home_expectation + away_expectation


def compute_team_lambdas(home_form: TeamForm, away_form: TeamForm, *, home_adv: float = 1.05) -> tuple[float, float]:
    """Return (lambda_home, lambda_away) from team forms."""
    lambda_home = max(0.1, (home_form.xgf_roll + away_form.xga_roll) / 2) * home_adv
    lambda_away = max(0.1, (away_form.xgf_roll + home_form.xga_roll) / 2) / home_adv
    return lambda_home, lambda_away


def poisson_over25_prob(lambda_total: float) -> float:
    lam = max(lambda_total, 0.0)
    return 1 - math.exp(-lam) * (1 + lam + (lam**2) / 2)


# ---------------------------------------------------------------------------
# Rolling xG from DB
# ---------------------------------------------------------------------------

def rolling_xg(
    db: Session,
    team_id: int,
    cutoff_dt: datetime,
    *,
    competition_id: int | None = None,
    window: int = 8,
    method: Literal['SMA', 'EMA'] = 'EMA',
) -> TeamForm | None:
    predicates = [
        Match.kickoff_utc < cutoff_dt,
        Match.status == MatchStatus.FINISHED,
        Match.home_xg.is_not(None),
        Match.away_xg.is_not(None),
        or_(Match.home_team_id == team_id, Match.away_team_id == team_id),
    ]
    if competition_id is not None:
        predicates.append(Match.competition_id == competition_id)

    stmt = select(Match).where(*predicates).order_by(Match.kickoff_utc.desc()).limit(window)
    matches = list(db.scalars(stmt).all())
    if not matches:
        return None

    ordered = list(reversed(matches))
    xgf_values: list[float] = []
    xga_values: list[float] = []

    for match in ordered:
        if match.home_team_id == team_id:
            xgf_values.append(float(match.home_xg or 0.0))
            xga_values.append(float(match.away_xg or 0.0))
        else:
            xgf_values.append(float(match.away_xg or 0.0))
            xga_values.append(float(match.home_xg or 0.0))

    if method == 'EMA':
        xgf_roll = _ema(xgf_values, window)
        xga_roll = _ema(xga_values, window)
    else:
        xgf_roll = sum(xgf_values) / len(xgf_values)
        xga_roll = sum(xga_values) / len(xga_values)

    return TeamForm(xgf_roll=xgf_roll, xga_roll=xga_roll, sample_size=len(matches))


def get_league_avg_total_xg(
    db: Session,
    competition_id: int,
    cutoff_dt: datetime,
    *,
    default_value: float,
) -> float:
    stmt = (
        select(func.avg(Match.home_xg + Match.away_xg))
        .where(
            Match.competition_id == competition_id,
            Match.status == MatchStatus.FINISHED,
            Match.kickoff_utc < cutoff_dt,
            Match.home_xg.is_not(None),
            Match.away_xg.is_not(None),
        )
    )
    value = db.scalar(stmt)
    if value is None:
        return default_value
    return float(value)


def get_league_avg_xg_split(
    db: Session,
    competition_id: int,
    cutoff_dt: datetime,
    *,
    default_total: float,
) -> tuple[float, float]:
    """Return (avg_xg_scored_per_team, avg_xg_conceded_per_team).

    Each team's "scored" xG is their home_xg when home and away_xg
    when away — but since every scored goal is conceded by the opponent,
    the league averages are symmetric in a balanced league. Computing
    them separately allows for mid-season imbalances and makes the
    shrinkage intent explicit.
    """
    stmt = (
        select(func.avg(Match.home_xg), func.avg(Match.away_xg))
        .where(
            Match.competition_id == competition_id,
            Match.status == MatchStatus.FINISHED,
            Match.kickoff_utc < cutoff_dt,
            Match.home_xg.is_not(None),
            Match.away_xg.is_not(None),
        )
    )
    row = db.execute(stmt).one_or_none()
    if row is None or row[0] is None or row[1] is None:
        half = default_total / 2.0
        return half, half
    avg_home_xg = float(row[0])
    avg_away_xg = float(row[1])
    # Per-team average: a team scores avg(home_xg) at home and avg(away_xg) away,
    # and concedes avg(away_xg) at home and avg(home_xg) away.
    avg_xgf = (avg_home_xg + avg_away_xg) / 2.0
    avg_xga = (avg_away_xg + avg_home_xg) / 2.0
    return avg_xgf, avg_xga


# ---------------------------------------------------------------------------
# Shrinkage helper
# ---------------------------------------------------------------------------

def _apply_shrinkage(
    form: TeamForm,
    league_avg_xg: float,
    threshold: int,
    strength: float,
    *,
    league_avg_xgf: float | None = None,
    league_avg_xga: float | None = None,
) -> tuple[TeamForm, bool]:
    """Blend team form toward league average when sample is sparse.

    When ``league_avg_xgf`` and ``league_avg_xga`` are provided, the
    shrinkage uses separate priors for attack and defence.  Otherwise
    falls back to ``league_avg_xg / 2`` for both (legacy behaviour).

    Returns (possibly adjusted TeamForm, shrinkage_applied_flag).
    """
    if form.sample_size >= threshold:
        return form, False
    # Linearly interpolate: fewer matches → more weight to league avg
    ratio = form.sample_size / max(1, threshold)
    w_team = ratio + (1.0 - strength) * (1.0 - ratio)
    w_league = 1.0 - w_team
    prior_xgf = league_avg_xgf if league_avg_xgf is not None else league_avg_xg / 2.0
    prior_xga = league_avg_xga if league_avg_xga is not None else league_avg_xg / 2.0
    return TeamForm(
        xgf_roll=w_team * form.xgf_roll + w_league * prior_xgf,
        xga_roll=w_team * form.xga_roll + w_league * prior_xga,
        sample_size=form.sample_size,
    ), True


def _team_form_cache_key(team_id: int, competition_id: int | None) -> tuple[int, int | None]:
    return team_id, competition_id


def _shrinkage_params_for_competition_sample(
    sample_size: int,
    settings: Settings,
) -> tuple[int, float]:
    if sample_size < _COMPETITION_MIN_SAMPLE:
        return _COMPETITION_MIN_SAMPLE, max(_COMPETITION_STRONG_SHRINKAGE, settings.SHRINKAGE_STRENGTH)
    return settings.SHRINKAGE_THRESHOLD, settings.SHRINKAGE_STRENGTH


def _build_team_mapping_confidence_cache(
    db: Session,
    team_ids: set[int],
) -> dict[int, float]:
    """Build {team_id: mapping_confidence} for relevant provider sources."""
    if not team_ids:
        return {}

    rows = db.execute(
        select(TeamMap.team_id, TeamMap.source)
        .where(
            TeamMap.team_id.in_(team_ids),
            func.lower(TeamMap.source).in_(_MAPPING_SOURCES),
        )
    ).all()

    coverage: dict[int, set[str]] = {tid: set() for tid in team_ids}
    for team_id, source in rows:
        if source:
            coverage[team_id].add(str(source).strip().lower())

    denom = float(len(_MAPPING_SOURCES))
    return {tid: (len(srcs) / denom if denom > 0 else 0.0) for tid, srcs in coverage.items()}


def _compute_source_completeness(
    *,
    has_xg: bool,
    sample_home: int,
    sample_away: int,
    model_window: int,
) -> float:
    """0-1 source completeness score from xG availability + sample sufficiency."""
    sample_component = min(1.0, min(sample_home, sample_away) / max(1, model_window))
    xg_component = 1.0 if has_xg else 0.35
    return min(1.0, 0.6 * xg_component + 0.4 * sample_component)


# ---------------------------------------------------------------------------
# High-level: single match → full probabilities
# ---------------------------------------------------------------------------

def _resolve_forms(
    db: Session,
    match: Match,
    settings: Settings,
    team_form_cache: dict[tuple[int, int | None], TeamForm | None] | None = None,
    league_avg_cache: dict[int, float] | None = None,
) -> tuple[TeamForm, TeamForm, str] | None:
    """Resolve team forms with fallback logic. Returns (home_form, away_form, basis) or None."""
    cache = team_form_cache if team_form_cache is not None else {}
    lavg_cache = league_avg_cache if league_avg_cache is not None else {}

    for tid in (match.home_team_id, match.away_team_id):
        cache_key = _team_form_cache_key(tid, match.competition_id)
        if cache_key not in cache:
            cache[cache_key] = rolling_xg(
                db,
                tid,
                match.kickoff_utc,
                competition_id=match.competition_id,
                window=settings.MODEL_WINDOW,
                method=settings.MODEL_METHOD,
            )

    home_form = cache[_team_form_cache_key(match.home_team_id, match.competition_id)]
    away_form = cache[_team_form_cache_key(match.away_team_id, match.competition_id)]

    if home_form is None or away_form is None:
        if settings.XG_FALLBACK_MODE == 'INSUFFICIENT':
            return None

        if match.competition_id not in lavg_cache:
            lavg_cache[match.competition_id] = get_league_avg_total_xg(
                db, match.competition_id, match.kickoff_utc, default_value=settings.LEAGUE_AVG_TOTAL_XG,
            )
        ft = lavg_cache[match.competition_id]
        fallback = TeamForm(xgf_roll=ft / 2, xga_roll=ft / 2, sample_size=0)
        home_form = home_form or fallback
        away_form = away_form or fallback
        basis = 'league_avg_fallback'
    else:
        basis = 'rolling_xg'

    return home_form, away_form, basis


def _resolve_forms_enhanced(
    db: Session,
    match: Match,
    settings: Settings,
    team_form_cache: dict[tuple[int, int | None], TeamForm | None] | None = None,
    league_avg_cache: dict[int, float] | None = None,
    mapping_confidence_cache: dict[int, float] | None = None,
) -> tuple[TeamForm, TeamForm, str, DataQualityInfo] | None:
    """Resolve team forms with shrinkage + data quality. Returns (home, away, basis, quality) or None."""
    cache = team_form_cache if team_form_cache is not None else {}
    lavg_cache = league_avg_cache if league_avg_cache is not None else {}
    map_cache = mapping_confidence_cache if mapping_confidence_cache is not None else {}

    for tid in (match.home_team_id, match.away_team_id):
        cache_key = _team_form_cache_key(tid, match.competition_id)
        if cache_key not in cache:
            cache[cache_key] = rolling_xg(
                db,
                tid,
                match.kickoff_utc,
                competition_id=match.competition_id,
                window=settings.MODEL_WINDOW,
                method=settings.MODEL_METHOD,
            )

    home_form = cache[_team_form_cache_key(match.home_team_id, match.competition_id)]
    away_form = cache[_team_form_cache_key(match.away_team_id, match.competition_id)]
    has_xg = home_form is not None and away_form is not None

    if home_form is None or away_form is None:
        if settings.XG_FALLBACK_MODE == 'INSUFFICIENT':
            return None

        if match.competition_id not in lavg_cache:
            lavg_cache[match.competition_id] = get_league_avg_total_xg(
                db, match.competition_id, match.kickoff_utc, default_value=settings.LEAGUE_AVG_TOTAL_XG,
            )
        ft = lavg_cache[match.competition_id]
        fallback = TeamForm(xgf_roll=ft / 2, xga_roll=ft / 2, sample_size=0)
        home_form = home_form or fallback
        away_form = away_form or fallback
        basis = 'league_avg_fallback'
    else:
        basis = 'rolling_xg'

    # Apply shrinkage for sparse data with separate offensive/defensive priors
    if match.competition_id not in lavg_cache:
        lavg_cache[match.competition_id] = get_league_avg_total_xg(
            db, match.competition_id, match.kickoff_utc, default_value=settings.LEAGUE_AVG_TOTAL_XG,
        )
    league_avg = lavg_cache[match.competition_id]

    avg_xgf, avg_xga = get_league_avg_xg_split(
        db, match.competition_id, match.kickoff_utc, default_total=settings.LEAGUE_AVG_TOTAL_XG,
    )
    home_threshold, home_strength = _shrinkage_params_for_competition_sample(home_form.sample_size, settings)
    home_form, shrink_h = _apply_shrinkage(
        home_form, league_avg, home_threshold, home_strength,
        league_avg_xgf=avg_xgf, league_avg_xga=avg_xga,
    )
    away_threshold, away_strength = _shrinkage_params_for_competition_sample(away_form.sample_size, settings)
    away_form, shrink_a = _apply_shrinkage(
        away_form, league_avg, away_threshold, away_strength,
        league_avg_xgf=avg_xgf, league_avg_xga=avg_xga,
    )
    shrinkage_applied = shrink_h or shrink_a

    if shrinkage_applied and basis == 'rolling_xg':
        basis = 'rolling_xg_shrunk'

    map_home = map_cache.get(match.home_team_id, 0.5)
    map_away = map_cache.get(match.away_team_id, 0.5)
    mapping_confidence = (map_home + map_away) / 2.0
    source_completeness = _compute_source_completeness(
        has_xg=has_xg,
        sample_home=home_form.sample_size,
        sample_away=away_form.sample_size,
        model_window=settings.MODEL_WINDOW,
    )

    quality = DataQualityInfo(
        sample_home=home_form.sample_size,
        sample_away=away_form.sample_size,
        has_xg=has_xg,
        shrinkage_applied=shrinkage_applied,
        mapping_confidence=round(mapping_confidence, 4),
        source_completeness=round(source_completeness, 4),
        sample_min=min(home_form.sample_size, away_form.sample_size),
        xg_fallback_applied=not has_xg,
        goal_feature_quality=goal_feature_quality_marker(
            sample_home=home_form.sample_size,
            sample_away=away_form.sample_size,
            has_xg=has_xg,
            shrinkage_applied=shrinkage_applied,
            min_sample=settings.MIN_SAMPLE_SIZE,
            good_sample=settings.MODEL_WINDOW,
        ),
        quality_score=compute_data_quality_score(
            home_form.sample_size,
            away_form.sample_size,
            has_xg,
            shrinkage_applied,
            mapping_confidence=mapping_confidence,
            source_completeness=source_completeness,
            min_sample=settings.MIN_SAMPLE_SIZE,
            good_sample=settings.MODEL_WINDOW,
        ),
    )

    return home_form, away_form, basis, quality


def compute_full_probabilities(db: Session, match: Match, settings: Settings) -> MatchProbabilities | None:
    """Compute full multi-market probabilities for a single match."""
    result = _resolve_forms(db, match, settings)
    if result is None:
        return None
    home_form, away_form, basis = result
    lh, la = compute_team_lambdas(home_form, away_form, home_adv=settings.HOME_ADV)
    return compute_match_probabilities(lh, la, basis)


def compute_full_probabilities_batch(
    db: Session,
    matches: list[Match],
    settings: Settings,
) -> dict[int, MatchProbabilities | None]:
    """Compute full multi-market probabilities for multiple matches with caching."""
    team_form_cache: dict[tuple[int, int | None], TeamForm | None] = {}
    league_avg_cache: dict[int, float] = {}
    results: dict[int, MatchProbabilities | None] = {}

    for match in matches:
        result = _resolve_forms(db, match, settings, team_form_cache, league_avg_cache)
        if result is None:
            results[match.id] = None
            continue
        home_form, away_form, basis = result
        lh, la = compute_team_lambdas(home_form, away_form, home_adv=settings.HOME_ADV)
        results[match.id] = compute_match_probabilities(lh, la, basis)

    return results


# ---------------------------------------------------------------------------
# Enhanced: model registry + data quality (Phase 1)
# ---------------------------------------------------------------------------

def compute_full_probabilities_enhanced(
    db: Session,
    match: Match,
    settings: Settings,
) -> tuple[MatchProbabilities, DataQualityInfo] | None:
    """Enhanced single-match computation using model registry + shrinkage."""
    mapping_cache = _build_team_mapping_confidence_cache(db, {match.home_team_id, match.away_team_id})
    result = _resolve_forms_enhanced(db, match, settings, mapping_confidence_cache=mapping_cache)
    if result is None:
        return None
    home_form, away_form, basis, quality = result
    lh, la = compute_team_lambdas(home_form, away_form, home_adv=settings.HOME_ADV)
    model = get_model(settings.MODEL_NAME)
    probs = model.predict(lh, la)
    # Override basis from forms + model name
    probs.basis = f'{basis}+{model.name}'
    return probs, quality


def compute_full_probabilities_enhanced_batch(
    db: Session,
    matches: list[Match],
    settings: Settings,
) -> dict[int, tuple[MatchProbabilities, DataQualityInfo] | None]:
    """Enhanced batch computation using model registry + shrinkage + caching."""
    team_form_cache: dict[tuple[int, int | None], TeamForm | None] = {}
    league_avg_cache: dict[int, float] = {}
    team_ids = {m.home_team_id for m in matches} | {m.away_team_id for m in matches}
    mapping_confidence_cache = _build_team_mapping_confidence_cache(db, team_ids)
    results: dict[int, tuple[MatchProbabilities, DataQualityInfo] | None] = {}

    model = get_model(settings.MODEL_NAME)

    for match in matches:
        result = _resolve_forms_enhanced(
            db,
            match,
            settings,
            team_form_cache,
            league_avg_cache,
            mapping_confidence_cache,
        )
        if result is None:
            results[match.id] = None
            continue
        home_form, away_form, basis, quality = result
        lh, la = compute_team_lambdas(home_form, away_form, home_adv=settings.HOME_ADV)
        probs = model.predict(lh, la)
        probs.basis = f'{basis}+{model.name}'
        results[match.id] = (probs, quality)

    return results


# Legacy batch (kept for backward compat with OU-only endpoint) -----------

def compute_over_under_probabilities(db: Session, match: Match, settings: Settings) -> ModelingResult | None:
    full = compute_full_probabilities(db, match, settings)
    if full is None:
        return None
    ou25 = full.ou.get(2.5)
    if ou25 is None:
        return None
    return ModelingResult(p_over=ou25.p_over, p_under=ou25.p_under, basis=full.basis)


def compute_over_under_probabilities_batch(
    db: Session,
    matches: list[Match],
    settings: Settings,
) -> dict[int, ModelingResult | None]:
    full_map = compute_full_probabilities_batch(db, matches, settings)
    results: dict[int, ModelingResult | None] = {}
    for mid, full in full_map.items():
        if full is None:
            results[mid] = None
        else:
            ou25 = full.ou.get(2.5)
            results[mid] = ModelingResult(p_over=ou25.p_over, p_under=ou25.p_under, basis=full.basis) if ou25 else None
    return results


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def _ema(values: list[float], period: int) -> float:
    alpha = 2 / (period + 1)
    acc = values[0]
    for value in values[1:]:
        acc = alpha * value + (1 - alpha) * acc
    return acc
