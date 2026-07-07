from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Competition, Match, MatchStatus, Team
from app.schemas import (
    AdminOddsMappingCandidate,
    AdminOddsMappingDebugResponse,
    AdminOddsMappingIssue,
    AdminOddsMatchLinkFailure,
    CompetitionCode,
)
from app.services.ingest_service import IngestService
from app.services.mapping_service import canonical_fuzzy_match, canonical_team_name, resolve_team


def build_admin_odds_mapping_debug_response(
    *,
    db: Session,
    ingest_service: IngestService,
    season: int,
    competitions: list[CompetitionCode],
    window_days: int,
    events_limit: int,
    issues_limit: int,
    match_link_samples: int,
) -> AdminOddsMappingDebugResponse:
    now_utc = datetime.now(timezone.utc)
    competition_codes = [code.value for code in competitions]
    competition_set = set(competition_codes)
    odds_provider = ingest_service._odds_provider

    events = odds_provider.fetch_events(
        sport='football',
        date_from=now_utc,
        date_to=now_utc + timedelta(days=window_days),
        limit=events_limit,
    )

    all_teams = list(db.scalars(select(Team)).all())
    issue_state: dict[str, dict[str, object]] = {}
    link_failures: list[AdminOddsMatchLinkFailure] = []
    events_in_scope = 0
    events_out_of_scope = 0
    events_mapping_failed = 0
    events_mapping_ambiguous = 0
    events_match_link_failed = 0
    events_mapped_to_match = 0

    for event in events:
        competition_hint = infer_odds_competition(event.league_name)
        if competition_hint is None or competition_hint not in competition_set:
            events_out_of_scope += 1
            continue
        events_in_scope += 1

        home_team, home_status = resolve_odds_team_for_debug(db, source_name=event.home_team_name, all_teams=all_teams)
        away_team, away_status = resolve_odds_team_for_debug(db, source_name=event.away_team_name, all_teams=all_teams)

        if home_status != 'resolved':
            track_odds_mapping_issue(
                issue_state,
                source_team_name=event.home_team_name,
                status=home_status,
                league_name=event.league_name,
            )
        if away_status != 'resolved':
            track_odds_mapping_issue(
                issue_state,
                source_team_name=event.away_team_name,
                status=away_status,
                league_name=event.league_name,
            )

        if home_status == 'ambiguous' or away_status == 'ambiguous':
            events_mapping_ambiguous += 1
        if home_team is None or away_team is None:
            events_mapping_failed += 1
            continue

        matched = find_odds_debug_match(
            db,
            competition_codes=[competition_hint],
            home_team_id=home_team.id,
            away_team_id=away_team.id,
            event_kickoff=event.kickoff_utc,
        )
        if not matched:
            events_match_link_failed += 1
            if len(link_failures) < match_link_samples:
                inferred_competition = (
                    CompetitionCode(competition_hint)
                    if competition_hint in {item.value for item in CompetitionCode}
                    else None
                )
                link_failures.append(
                    AdminOddsMatchLinkFailure(
                        event_id=event.event_id,
                        inferred_competition=inferred_competition,
                        league_name=event.league_name,
                        kickoff_utc=event.kickoff_utc,
                        home_team_name=event.home_team_name,
                        away_team_name=event.away_team_name,
                        home_team_id=home_team.id,
                        away_team_id=away_team.id,
                    )
                )
            continue

        events_mapped_to_match += 1

    issues = build_odds_mapping_issues(
        issue_state=issue_state,
        all_teams=all_teams,
        issues_limit=issues_limit,
    )

    provider_warnings = list(dict.fromkeys(odds_provider.consume_warnings()))

    return AdminOddsMappingDebugResponse(
        generated_at=now_utc,
        season=season,
        competitions=competitions,
        window_days=window_days,
        events_requested=len(events),
        events_in_scope=events_in_scope,
        events_out_of_scope=events_out_of_scope,
        events_mapping_failed=events_mapping_failed,
        events_mapping_ambiguous=events_mapping_ambiguous,
        events_match_link_failed=events_match_link_failed,
        events_mapped_to_match=events_mapped_to_match,
        warnings=provider_warnings,
        issues=issues,
        match_link_failures=link_failures,
    )


def infer_odds_competition(league_name: str | None) -> str | None:
    text = str(league_name or '').strip().lower()
    if not text:
        return None

    if any(tag in text for tag in ('women', 'u19', 'u21', 'u23', 'youth', 'reserve')):
        return None

    if (
        text == 'wc'
        or 'fifa world cup' in text
        or 'world cup 2026' in text
        or 'soccer - fifa world cup' in text
    ):
        return CompetitionCode.WC.value

    if 'champions league' in text:
        has_non_uefa_hint = any(tag in text for tag in ('afc', 'caf', 'concacaf', 'ofc'))
        if not has_non_uefa_hint:
            return CompetitionCode.CL.value

    if (
        'laliga2' in text
        or 'laliga 2' in text
        or 'la liga 2' in text
        or 'hypermotion' in text
        or 'segunda' in text
        or 'copa de la liga' in text
    ):
        return None
    if text in {'la liga', 'laliga'} or text.startswith('la liga ') or text.startswith('laliga '):
        return CompetitionCode.PD.value
    if 'spain' in text and ('la liga' in text or 'laliga' in text):
        return CompetitionCode.PD.value
    if 'spain' in text and ('primera division' in text or 'primera división' in text):
        return CompetitionCode.PD.value
    if (
        'premier league 2' in text
        or 'premier league cup' in text
        or 'northern premier' in text
        or 'southern premier' in text
        or 'premiership' in text
        or 'amateur' in text
        or 'u18' in text
    ):
        return None
    if (
        text == 'epl'
        or text == 'premier league'
        or 'english premier league' in text
        or ('england' in text and 'epl' in text)
        or ('england' in text and 'premier league' in text)
    ):
        return CompetitionCode.EPL.value
    return None


def resolve_odds_team_for_debug(
    db: Session,
    *,
    source_name: str,
    all_teams: list[Team],
) -> tuple[Team | None, str]:
    team = resolve_team(db, 'odds-api', source_name, _all_teams=all_teams)
    if team is not None:
        return team, 'resolved'
    return None, odds_mapping_status_from_candidates(source_name, all_teams)


def odds_mapping_status_from_candidates(source_name: str, all_teams: list[Team]) -> str:
    canonical = canonical_team_name(source_name)
    if not canonical:
        return 'not_found'

    candidate_ids: set[int] = set()
    for candidate in all_teams:
        names = [candidate.official_name, *candidate.aliases]
        for raw_name in names:
            team_canonical = canonical_team_name(raw_name)
            if not team_canonical:
                continue
            if canonical_fuzzy_match(canonical, team_canonical):
                candidate_ids.add(candidate.id)
                break

    if len(candidate_ids) > 1:
        return 'ambiguous'
    return 'not_found'


def track_odds_mapping_issue(
    issue_state: dict[str, dict[str, object]],
    *,
    source_team_name: str,
    status: str,
    league_name: str | None,
) -> None:
    key = source_team_name.strip()
    if not key:
        return
    row = issue_state.setdefault(
        key,
        {
            'source_team_name': key,
            'canonical_name': canonical_team_name(key),
            'occurrences': 0,
            'not_found_count': 0,
            'ambiguous_count': 0,
            'example_leagues': set(),
        },
    )
    row['occurrences'] = int(row.get('occurrences', 0)) + 1
    if status == 'ambiguous':
        row['ambiguous_count'] = int(row.get('ambiguous_count', 0)) + 1
    else:
        row['not_found_count'] = int(row.get('not_found_count', 0)) + 1
    leagues = row.get('example_leagues')
    if isinstance(leagues, set) and league_name:
        leagues.add(str(league_name).strip())


def find_odds_debug_match(
    db: Session,
    *,
    competition_codes: list[str],
    home_team_id: int,
    away_team_id: int,
    event_kickoff: datetime,
) -> bool:
    if not competition_codes:
        return False
    tolerance = timedelta(hours=24)
    stmt = (
        select(Match.id)
        .join(Competition, Competition.id == Match.competition_id)
        .where(
            Competition.code.in_(competition_codes),
            Match.status == MatchStatus.SCHEDULED,
            Match.home_team_id == home_team_id,
            Match.away_team_id == away_team_id,
            Match.kickoff_utc >= event_kickoff - tolerance,
            Match.kickoff_utc <= event_kickoff + tolerance,
        )
        .limit(1)
    )
    return db.scalar(stmt) is not None


def build_odds_mapping_issues(
    *,
    issue_state: dict[str, dict[str, object]],
    all_teams: list[Team],
    issues_limit: int,
) -> list[AdminOddsMappingIssue]:
    rows = sorted(
        issue_state.values(),
        key=lambda item: (-int(item.get('occurrences', 0)), str(item.get('source_team_name', '')).lower()),
    )
    issues: list[AdminOddsMappingIssue] = []
    for raw in rows[:issues_limit]:
        source_team_name = str(raw.get('source_team_name') or '').strip()
        candidates = build_odds_mapping_candidates(source_team_name, all_teams, limit=5)
        recommendation = build_odds_mapping_recommendation(source_team_name, candidates)
        leagues = raw.get('example_leagues')
        example_leagues = sorted(str(item) for item in leagues)[:5] if isinstance(leagues, set) else []
        issues.append(
            AdminOddsMappingIssue(
                source_team_name=source_team_name,
                canonical_name=str(raw.get('canonical_name') or ''),
                occurrences=int(raw.get('occurrences', 0)),
                not_found_count=int(raw.get('not_found_count', 0)),
                ambiguous_count=int(raw.get('ambiguous_count', 0)),
                example_leagues=example_leagues,
                candidate_teams=candidates,
                recommendation=recommendation,
            )
        )
    return issues


def build_odds_mapping_candidates(
    source_team_name: str,
    all_teams: list[Team],
    *,
    limit: int = 5,
) -> list[AdminOddsMappingCandidate]:
    canonical = canonical_team_name(source_team_name)
    if not canonical:
        return []

    scored: list[tuple[float, str, Team]] = []
    for team in all_teams:
        best_score = 0.0
        best_reason = ''
        names = [team.official_name, *team.aliases]
        for name in names:
            candidate_canonical = canonical_team_name(name)
            score, reason = odds_candidate_score(canonical, candidate_canonical)
            if score > best_score:
                best_score = score
                best_reason = reason
        if best_score <= 0:
            continue
        scored.append((best_score, best_reason, team))

    scored.sort(key=lambda item: (-item[0], item[2].official_name.lower()))
    return [
        AdminOddsMappingCandidate(
            team_id=team.id,
            official_name=team.official_name,
            score=round(score, 4),
            match_reason=reason,
        )
        for score, reason, team in scored[:limit]
    ]


def odds_candidate_score(source_canonical: str, target_canonical: str) -> tuple[float, str]:
    if not source_canonical or not target_canonical:
        return 0.0, 'none'
    if source_canonical == target_canonical:
        return 1.0, 'canonical_exact'
    if canonical_fuzzy_match(source_canonical, target_canonical):
        shorter = min(len(source_canonical), len(target_canonical))
        longer = max(len(source_canonical), len(target_canonical))
        ratio = shorter / longer if longer > 0 else 0.0
        return 0.82 + 0.13 * ratio, 'canonical_substring'

    source_tokens = {token for token in source_canonical.split(' ') if token}
    target_tokens = {token for token in target_canonical.split(' ') if token}
    if not source_tokens or not target_tokens:
        return 0.0, 'none'
    overlap = source_tokens & target_tokens
    if not overlap:
        return 0.0, 'none'
    union = source_tokens | target_tokens
    jaccard = len(overlap) / len(union) if union else 0.0
    if jaccard <= 0:
        return 0.0, 'none'
    return 0.45 + (0.4 * jaccard), 'token_overlap'


def build_odds_mapping_recommendation(
    source_team_name: str,
    candidates: list[AdminOddsMappingCandidate],
) -> str | None:
    if not candidates:
        return 'Sin candidato claro: revisar team mapping manualmente.'
    top = candidates[0]
    second = candidates[1] if len(candidates) > 1 else None
    margin = top.score - second.score if second is not None else 1.0

    if top.score >= 0.97 and margin >= 0.1:
        return f"Sugerido: mapear '{source_team_name}' -> '{top.official_name}'."
    if top.score >= 0.9 and margin >= 0.2:
        return f"Probable match: '{top.official_name}' (validar y mapear)."
    return 'Ambiguo: revisar candidatos antes de mapear.'
