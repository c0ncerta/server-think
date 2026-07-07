from __future__ import annotations

import re
import unicodedata
from typing import Iterable

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Team, TeamMap


_NOISE_TOKENS = {
    'fc',
    'cf',
    'ac',
    'cd',
    'and',
    'club',
    'de',
    'la',
    'el',
    'the',
    'uefa',
}

_MIN_SAFE_SUBSTRING_CANONICAL_LENGTH = 5
_SINGLE_TOKEN_CONTEXT_TOKENS = {
    'real',
    'atletico',
    'deportivo',
    'athletic',
    'sporting',
    'united',
    'city',
    'town',
}
_HIGH_IMPACT_CANONICAL_ALIASES = {
    'athletic bilbao': 'athletic',
    'bayer leverkusen': 'bayer 04 leverkusen',
    'bayern munich': 'bayern munchen',
    'bodoe glimt': 'bodo glimt',
    'galatasaray istanbul': 'galatasaray',
}


def normalize_team_name(name: str) -> str:
    normalized = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode('ascii')
    normalized = normalized.lower().strip()
    normalized = re.sub(r'[^a-z0-9\s]', ' ', normalized)
    normalized = re.sub(r'\s+', ' ', normalized).strip()
    return normalized


def canonical_team_name(name: str) -> str:
    tokens = [token for token in normalize_team_name(name).split(' ') if token and token not in _NOISE_TOKENS]
    canonical = ' '.join(tokens)
    return _HIGH_IMPACT_CANONICAL_ALIASES.get(canonical, canonical)


def canonical_fuzzy_match(left: str, right: str) -> bool:
    """Safe fuzzy matching between canonical team names.

    Keeps exact equality and allows substring fallback only when:
    - the shorter side has a meaningful length (>=5 chars), and
    - the match happens on word boundaries (prevents alias drift like ATA -> Atalanta).
    """
    left_clean = left.strip()
    right_clean = right.strip()
    if not left_clean or not right_clean:
        return False
    if left_clean == right_clean:
        return True

    shorter, longer = (
        (left_clean, right_clean) if len(left_clean) <= len(right_clean) else (right_clean, left_clean)
    )
    if len(shorter) < _MIN_SAFE_SUBSTRING_CANONICAL_LENGTH:
        return False

    shorter_tokens = shorter.split(' ')
    longer_tokens = longer.split(' ')
    if len(shorter_tokens) == 1 and len(longer_tokens) > 1:
        token = shorter_tokens[0]
        if token not in longer_tokens:
            return False
        extra_tokens = [value for value in longer_tokens if value != token]
        return bool(extra_tokens) and all(value in _SINGLE_TOKEN_CONTEXT_TOKENS for value in extra_tokens)

    start = longer.find(shorter)
    while start >= 0:
        end = start + len(shorter)
        before_ok = start == 0 or longer[start - 1] == ' '
        after_ok = end == len(longer) or longer[end] == ' '
        if before_ok and after_ok:
            return True
        start = longer.find(shorter, start + 1)
    return False


def resolve_team(
    db: Session,
    source: str,
    source_name: str,
    *,
    _all_teams: list[Team] | None = None,
) -> Team | None:
    """Resolve a team by source mapping, official name, or fuzzy match.

    Pass ``_all_teams`` to avoid loading all teams from DB on every call
    (useful when resolving many teams in a batch).
    """
    source_norm = source.strip().lower()
    name_norm = source_name.strip()

    mapped_stmt = (
        select(Team)
        .join(TeamMap, TeamMap.team_id == Team.id)
        .where(
            func.lower(TeamMap.source) == source_norm,
            func.lower(TeamMap.source_name) == name_norm.lower(),
        )
        .limit(1)
    )
    mapped = db.scalar(mapped_stmt)
    if mapped:
        return mapped

    team = db.scalar(select(Team).where(func.lower(Team.official_name) == name_norm.lower()).limit(1))
    if team:
        return team

    canonical = canonical_team_name(source_name)
    all_teams = _all_teams if _all_teams is not None else list(db.scalars(select(Team)).all())
    candidates: list[Team] = []
    for candidate in all_teams:
        names = [candidate.official_name, *candidate.aliases]
        canonicals = [canonical_team_name(value) for value in names if value]
        if canonical and canonical in canonicals:
            candidates.append(candidate)
            continue
        if canonical:
            for team_canonical in canonicals:
                if canonical_fuzzy_match(canonical, team_canonical):
                    candidates.append(candidate)
                    break

    unique_candidates = _dedupe_teams(candidates)
    if len(unique_candidates) == 1:
        return unique_candidates[0]

    return None


def ensure_team_map(db: Session, source: str, source_name: str, team_id: int) -> TeamMap:
    source_norm = source.strip().lower()
    source_name_clean = source_name.strip()

    # Use a DB-level upsert to avoid duplicate inserts inside the same transaction.
    stmt = (
        insert(TeamMap)
        .values(source=source_norm, source_name=source_name_clean, team_id=team_id)
        .on_conflict_do_update(
            constraint='uq_team_map_source_name',
            set_={'team_id': team_id},
        )
        .returning(TeamMap.id)
    )
    team_map_id = db.execute(stmt).scalar_one()
    row = db.get(TeamMap, team_map_id)
    if row is not None:
        return row

    fallback = db.scalar(
        select(TeamMap)
        .where(func.lower(TeamMap.source) == source_norm, func.lower(TeamMap.source_name) == source_name_clean.lower())
        .limit(1)
    )  # pragma: no cover
    if fallback is None:  # pragma: no cover
        raise RuntimeError('Failed to upsert team mapping row.')
    return fallback


def resolve_or_create_team(
    db: Session,
    *,
    source: str,
    source_name: str,
    aliases: Iterable[str] | None = None,
) -> Team:
    aliases_list = [value.strip() for value in (aliases or []) if value and value.strip()]

    team = resolve_team(db, source, source_name)
    if team is None:
        team = Team(official_name=source_name.strip(), aliases=[])
        db.add(team)
        db.flush()

    merged_aliases = {alias for alias in team.aliases}
    merged_aliases.update(aliases_list)
    merged_aliases.add(source_name.strip())
    team.aliases = sorted(alias for alias in merged_aliases if alias and alias != team.official_name)

    ensure_team_map(db, source, source_name, team.id)
    return team


def _dedupe_teams(items: list[Team]) -> list[Team]:
    seen: set[int] = set()
    deduped: list[Team] = []
    for item in items:
        if item.id in seen:
            continue
        seen.add(item.id)
        deduped.append(item)
    return deduped
