from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

from app.core.settings import Settings
from app.providers.odds_api_io_provider import OddsApiEvent, OddsLine
from app.schemas import CompetitionCode
from app.models import MatchStatus, Team
from app.services.ingest_service import (
    IngestService,
    _build_fallback_event_lookup,
    _diag_segment,
    _find_fallback_event,
    _infer_competition_code,
    _missing_requested_market_keys,
    _mapping_status_from_candidates,
    _normalize_football_match_status,
    _required_market_selections,
    _resolve_odds_team_with_status,
    build_diagnostics_catalog,
    build_diagnostics_summary,
    resolve_requested_market_keys,
)
from app.services.mapping_service import canonical_fuzzy_match, canonical_team_name


class _DummySession:
    def scalar(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return None


class _NoopProvider:
    def consume_warnings(self) -> list[str]:
        return []


class _DummyScalarValueDB:
    def __init__(self, value: object) -> None:
        self.value = value

    def scalar(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return self.value


class _DummyScalarListResult:
    def __init__(self, values: list[object]) -> None:
        self._values = values

    def all(self) -> list[object]:
        return list(self._values)


class _DummyRefreshDB:
    def __init__(self) -> None:
        self.added: list[object] = []

    def scalars(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return _DummyScalarListResult([])

    def execute(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return SimpleNamespace(all=lambda: [])

    def add(self, item: object) -> None:
        self.added.append(item)

    def commit(self) -> None:
        return None


class _StubOddsProvider:
    def __init__(
        self,
        *,
        events: list[OddsApiEvent] | None = None,
        lines_by_key: dict[tuple[str, str, tuple[str, ...]], list[OddsLine]] | None = None,
    ) -> None:
        self._events = list(events or [])
        self._lines_by_key = lines_by_key or {}
        self.rate_limited = False
        self.fetch_calls: list[tuple[str, str, tuple[str, ...]]] = []

    def fetch_events(self, *args, **kwargs) -> list[OddsApiEvent]:  # noqa: ANN002, ANN003
        return list(self._events)

    def fetch_all_odds_for_event(
        self,
        event_id: str,
        *,
        bookmaker: str,
        requested_market_keys: set[str] | None = None,
    ) -> list[OddsLine]:
        key = (event_id, bookmaker, tuple(sorted(requested_market_keys or set())))
        self.fetch_calls.append(key)
        return list(self._lines_by_key.get(key, []))

    def consume_warnings(self) -> list[str]:
        return []

    def consume_market_audits(self) -> list[object]:
        return []


def _team(team_id: int, name: str, aliases: list[str] | None = None) -> Team:
    return Team(id=team_id, official_name=name, aliases=aliases or [])


def _event(league_name: str) -> OddsApiEvent:
    return OddsApiEvent(
        event_id='evt-1',
        home_team_name='Home',
        away_team_name='Away',
        kickoff_utc=datetime(2026, 3, 10, 20, 0, tzinfo=timezone.utc),
        league_name=league_name,
    )


def _provider_key(event_id: str, bookmaker: str, requested_market_keys: set[str] | None) -> tuple[str, str, tuple[str, ...]]:
    return (event_id, bookmaker, tuple(sorted(requested_market_keys or set())))


def _line(
    *,
    bookmaker: str,
    market_key: str,
    selection: str,
    line: float,
    odds_decimal: float,
    captured_at: datetime | None = None,
) -> OddsLine:
    return OddsLine(
        bookmaker=bookmaker,
        market_key=market_key,
        selection=selection,
        line=line,
        odds_decimal=odds_decimal,
        captured_at=captured_at or datetime(2026, 3, 19, 18, 0, tzinfo=timezone.utc),
    )


def _patch_refresh_dependencies(monkeypatch) -> tuple[_DummyRefreshDB, SimpleNamespace, SimpleNamespace]:  # noqa: ANN001
    db = _DummyRefreshDB()
    home_team = SimpleNamespace(id=101)
    away_team = SimpleNamespace(id=202)
    match = SimpleNamespace(id=303)

    monkeypatch.setattr('app.services.ingest_service.collect_market_readiness_evidence', lambda db: {})
    monkeypatch.setattr(
        'app.services.ingest_service.resolve_requested_market_keys',
        lambda requested, readiness_evidence=None: (set(requested), {}, set()),
    )
    monkeypatch.setattr(
        'app.services.ingest_service._resolve_odds_team_with_status',
        lambda db, source_name, all_teams: (home_team, 'resolved')
        if 'villarreal' in str(source_name).lower()
        else (away_team, 'resolved'),
    )
    monkeypatch.setattr('app.services.ingest_service.ensure_team_map', lambda *args, **kwargs: None)
    monkeypatch.setattr(
        'app.services.ingest_service._find_scheduled_match',
        lambda *args, **kwargs: (match, CompetitionCode.PD.value),
    )
    return db, home_team, away_team


def _patch_refresh_routes(monkeypatch, routes: list[tuple[str, str, object, str]]) -> _DummyRefreshDB:  # noqa: ANN001
    db = _DummyRefreshDB()
    teams_by_name: dict[str, SimpleNamespace] = {}
    match_lookup: dict[tuple[int, int], tuple[object, str]] = {}
    next_team_id = 100

    for home_name, away_name, match, competition_code in routes:
        home_team = teams_by_name.setdefault(home_name, SimpleNamespace(id=next_team_id))
        if home_team.id == next_team_id:
            next_team_id += 1
        away_team = teams_by_name.setdefault(away_name, SimpleNamespace(id=next_team_id))
        if away_team.id == next_team_id:
            next_team_id += 1
        match_lookup[(home_team.id, away_team.id)] = (match, competition_code)

    monkeypatch.setattr('app.services.ingest_service.collect_market_readiness_evidence', lambda db: {})
    monkeypatch.setattr(
        'app.services.ingest_service.resolve_requested_market_keys',
        lambda requested, readiness_evidence=None: (set(requested), {}, set()),
    )
    monkeypatch.setattr(
        'app.services.ingest_service._resolve_odds_team_with_status',
        lambda db, source_name, all_teams: (teams_by_name.get(str(source_name)), 'resolved')
        if teams_by_name.get(str(source_name)) is not None
        else (None, 'not_found'),
    )
    monkeypatch.setattr('app.services.ingest_service.ensure_team_map', lambda *args, **kwargs: None)
    monkeypatch.setattr(
        'app.services.ingest_service._find_scheduled_match',
        lambda db, competition_codes, home_team_id, away_team_id, event_kickoff: match_lookup.get((home_team_id, away_team_id)),
    )
    return db


def test_mapping_status_not_found_for_broad_single_token_input():
    teams = [
        _team(1, 'Real Betis', ['Betis']),
        _team(2, 'Real Betis Balompie', ['Betis Balompie']),
    ]
    status = _mapping_status_from_candidates('Betis', teams)
    assert status == 'not_found'


def test_mapping_status_not_found_with_no_candidate():
    teams = [
        _team(1, 'Real Madrid', ['Madrid']),
        _team(2, 'Barcelona', ['Barca']),
    ]
    status = _mapping_status_from_candidates('Sevilla FC', teams)
    assert status == 'not_found'


def test_mapping_status_not_found_for_short_alias_substring_collision():
    teams = [
        _team(1, 'Deportivo Alavés', ['ALA', 'ATA', 'Alavés']),
    ]
    status = _mapping_status_from_candidates('Atalanta BC', teams)
    assert status == 'not_found'


def test_mapping_status_not_found_for_city_token_false_positive():
    teams = [
        _team(1, 'FC Barcelona', ['Barça', 'FCB']),
    ]
    status = _mapping_status_from_candidates('RCD Espanyol de Barcelona', teams)
    assert status == 'not_found'


def test_resolve_odds_team_with_status_reports_resolved_when_unique():
    db = _DummySession()
    teams = [
        _team(1, 'Real Madrid', ['Madrid']),
        _team(2, 'Barcelona', ['Barca']),
    ]
    team, status = _resolve_odds_team_with_status(db, source_name='Madrid', all_teams=teams)
    assert team is not None
    assert team.id == 1
    assert status == 'resolved'


def test_resolve_odds_team_with_status_avoids_short_alias_false_positive():
    db = _DummySession()
    teams = [
        _team(1, 'Deportivo Alavés', ['ALA', 'ATA', 'Alavés']),
    ]
    team, status = _resolve_odds_team_with_status(db, source_name='Atalanta BC', all_teams=teams)
    assert team is None
    assert status == 'not_found'


def test_resolve_odds_team_with_status_maps_athletic_bilbao_to_athletic_club():
    db = _DummySession()
    teams = [
        _team(1, 'Athletic Club', ['ATH', 'Athletic Bilbao']),
        _team(2, 'Real Betis Balompié', ['Betis']),
    ]
    team, status = _resolve_odds_team_with_status(db, source_name='Athletic Bilbao', all_teams=teams)
    assert team is not None
    assert team.id == 1
    assert status == 'resolved'


def test_resolve_canonical_team_ids_keeps_safe_fuzzy_match():
    ids, match_type = IngestService._resolve_canonical_team_ids(
        'celta vigo',
        {'rc celta vigo': {7}},
    )
    assert ids == {7}
    assert match_type == 'fuzzy'


def test_resolve_canonical_team_ids_blocks_short_alias_substring_collision():
    ids, match_type = IngestService._resolve_canonical_team_ids(
        'atalanta bc',
        {'ata': {9}},
    )
    assert ids == set()
    assert match_type == 'not_found'


def test_resolve_canonical_team_ids_blocks_city_token_false_positive():
    ids, match_type = IngestService._resolve_canonical_team_ids(
        'espanyol barcelona',
        {'barcelona': {9}},
    )
    assert ids == set()
    assert match_type == 'not_found'


def test_resolve_canonical_team_ids_keeps_single_token_descriptor_match():
    ids, match_type = IngestService._resolve_canonical_team_ids(
        'betis',
        {'real betis': {9}},
    )
    assert ids == {9}
    assert match_type == 'fuzzy'


def test_canonical_team_name_normalizes_ampersand_and_and_variants():
    left = canonical_team_name('Brighton & Hove Albion FC')
    right = canonical_team_name('Brighton and Hove Albion')
    assert left == 'brighton hove albion'
    assert right == 'brighton hove albion'
    assert canonical_fuzzy_match(left, right) is True


def test_canonical_team_name_applies_high_impact_aliases():
    assert canonical_team_name('Athletic Bilbao') == 'athletic'
    assert canonical_team_name('Bodoe/Glimt') == 'bodo glimt'
    assert canonical_team_name('Galatasaray Istanbul') == 'galatasaray'
    assert canonical_team_name('Bayern Munich') == 'bayern munchen'
    assert canonical_team_name('Bayer Leverkusen') == 'bayer 04 leverkusen'


def test_infer_competition_code_accepts_supported_leagues_only():
    assert _infer_competition_code(_event('UEFA Champions League')) == CompetitionCode.CL.value
    assert _infer_competition_code(_event('Soccer - FIFA World Cup')) == CompetitionCode.WC.value
    assert _infer_competition_code(_event('Spain - LaLiga')) == CompetitionCode.PD.value
    assert _infer_competition_code(_event('Spain - Primera División')) == CompetitionCode.PD.value
    assert _infer_competition_code(_event('England - Premier League')) == CompetitionCode.EPL.value
    assert _infer_competition_code(_event('Premier League')) == CompetitionCode.EPL.value
    assert _infer_competition_code(_event('EPL')) == CompetitionCode.EPL.value


def test_infer_competition_code_rejects_lookalike_leagues():
    assert _infer_competition_code(_event('Wales - Cymru Championship, North')) is None
    assert _infer_competition_code(_event('Chile - Primera B')) is None
    assert _infer_competition_code(_event('Chile - Copa de la Liga')) is None
    assert _infer_competition_code(_event('Spain - LaLiga 2')) is None
    assert _infer_competition_code(_event('Spain - Primera Division Women')) is None
    assert _infer_competition_code(_event('AFC Champions League')) is None
    assert _infer_competition_code(_event("UEFA Women's Champions League")) is None
    assert _infer_competition_code(_event('England - Premier League 2')) is None
    assert _infer_competition_code(_event('Northern Premier League')) is None


def test_normalize_football_match_status_maps_awarded_to_finished() -> None:
    assert _normalize_football_match_status('FINISHED') == MatchStatus.FINISHED
    assert _normalize_football_match_status('AWARDED') == MatchStatus.FINISHED
    assert _normalize_football_match_status('POSTPONED') == MatchStatus.POSTPONED


def test_find_fallback_event_matches_by_competition_team_and_kickoff():
    primary = OddsApiEvent(
        event_id='primary:1',
        home_team_name='Real Madrid',
        away_team_name='Barcelona',
        kickoff_utc=datetime(2026, 3, 10, 20, 0, tzinfo=timezone.utc),
        league_name='UEFA Champions League',
    )
    fallback_events = [
        OddsApiEvent(
            event_id='fallback:1',
            home_team_name='Real Madrid CF',
            away_team_name='FC Barcelona',
            kickoff_utc=datetime(2026, 3, 10, 20, 30, tzinfo=timezone.utc),
            league_name='UEFA Champions League',
        ),
        OddsApiEvent(
            event_id='fallback:2',
            home_team_name='Real Madrid CF',
            away_team_name='FC Barcelona',
            kickoff_utc=datetime(2026, 3, 11, 8, 0, tzinfo=timezone.utc),
            league_name='UEFA Champions League',
        ),
    ]
    lookup = _build_fallback_event_lookup(fallback_events)
    picked = _find_fallback_event(primary_event=primary, fallback_lookup=lookup, max_time_delta_hours=6)
    assert picked is not None
    assert picked.event_id == 'fallback:1'


def test_find_fallback_event_returns_none_when_time_gap_exceeds_limit():
    primary = OddsApiEvent(
        event_id='primary:1',
        home_team_name='Real Madrid',
        away_team_name='Barcelona',
        kickoff_utc=datetime(2026, 3, 10, 20, 0, tzinfo=timezone.utc),
        league_name='UEFA Champions League',
    )
    fallback_events = [
        OddsApiEvent(
            event_id='fallback:1',
            home_team_name='Real Madrid CF',
            away_team_name='FC Barcelona',
            kickoff_utc=datetime(2026, 3, 11, 20, 0, tzinfo=timezone.utc),
            league_name='UEFA Champions League',
        ),
    ]
    lookup = _build_fallback_event_lookup(fallback_events)
    picked = _find_fallback_event(primary_event=primary, fallback_lookup=lookup, max_time_delta_hours=6)
    assert picked is None


def test_diag_segment_normalizes_market_and_bookmaker_tokens():
    assert _diag_segment('OU_2_5') == 'ou_2_5'
    assert _diag_segment('winamax.es') == 'winamax_es'
    assert _diag_segment(' Match Result ') == 'match_result'


def test_required_market_selections_reflect_supported_market_shapes():
    assert _required_market_selections('MATCH_RESULT') == {'HOME', 'DRAW', 'AWAY'}
    assert _required_market_selections('BTTS') == {'YES', 'NO'}
    assert _required_market_selections('OU_2_5') == {'OVER', 'UNDER'}
    assert _required_market_selections('UNKNOWN_MARKET') == set()


def test_missing_requested_market_keys_flags_partial_market_coverage():
    payload = [
        OddsLine(
            bookmaker='stake',
            market_key='OU_2_5',
            selection='OVER',
            line=2.5,
            odds_decimal=1.91,
            captured_at=datetime(2026, 3, 19, 18, 0, tzinfo=timezone.utc),
        ),
        OddsLine(
            bookmaker='stake',
            market_key='OU_2_5',
            selection='UNDER',
            line=2.5,
            odds_decimal=1.91,
            captured_at=datetime(2026, 3, 19, 18, 0, tzinfo=timezone.utc),
        ),
        OddsLine(
            bookmaker='stake',
            market_key='MATCH_RESULT',
            selection='HOME',
            line=0.0,
            odds_decimal=1.9,
            captured_at=datetime(2026, 3, 19, 18, 0, tzinfo=timezone.utc),
        ),
        OddsLine(
            bookmaker='stake',
            market_key='MATCH_RESULT',
            selection='DRAW',
            line=0.0,
            odds_decimal=3.5,
            captured_at=datetime(2026, 3, 19, 18, 0, tzinfo=timezone.utc),
        ),
    ]

    missing = _missing_requested_market_keys(
        payload,
        requested_market_keys={'OU_2_5', 'MATCH_RESULT', 'BTTS'},
    )

    assert missing == {'MATCH_RESULT', 'BTTS'}


def test_refresh_odds_uses_fallback_for_missing_match_result_market(monkeypatch) -> None:
    db, _, _ = _patch_refresh_dependencies(monkeypatch)
    primary_event = OddsApiEvent(
        event_id='evt-primary',
        home_team_name='Villarreal CF',
        away_team_name='Real Sociedad',
        kickoff_utc=datetime(2026, 3, 20, 20, 0, tzinfo=timezone.utc),
        league_name='Spain - LaLiga',
    )
    fallback_event = OddsApiEvent(
        event_id='oddspapi:fixture-1',
        home_team_name='Villarreal CF',
        away_team_name='Real Sociedad',
        kickoff_utc=datetime(2026, 3, 20, 20, 15, tzinfo=timezone.utc),
        league_name='LaLiga',
    )
    primary_provider = _StubOddsProvider(
        events=[primary_event],
        lines_by_key={
            _provider_key('evt-primary', 'stake', {'OU_2_5', 'MATCH_RESULT'}): [
                _line(bookmaker='stake', market_key='OU_2_5', selection='OVER', line=2.5, odds_decimal=1.9),
                _line(bookmaker='stake', market_key='OU_2_5', selection='UNDER', line=2.5, odds_decimal=1.95),
            ],
        },
    )
    oddspapi_provider = _StubOddsProvider(
        events=[fallback_event],
        lines_by_key={
            _provider_key('oddspapi:fixture-1', 'stake', {'MATCH_RESULT'}): [
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=1.9),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.5),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.75),
            ],
        },
    )
    service = IngestService(
        football_provider=_NoopProvider(),  # type: ignore[arg-type]
        odds_provider=primary_provider,  # type: ignore[arg-type]
        odds_secondary_providers=[('oddspapi.com', oddspapi_provider)],  # type: ignore[list-item]
        settings=Settings(ODDS_API_IO_BOOKMAKERS='stake'),
    )

    counts = service.refresh_odds_stake(
        db,  # type: ignore[arg-type]
        competitions=['PD'],
        markets=['OU_2_5', 'MATCH_RESULT'],
        window_days=3,
    )

    assert counts == {'PD': 5}
    inserted_market_keys = {(row.market_key, row.selection, row.source) for row in db.added if hasattr(row, 'market_key')}
    assert ('OU_2_5', 'OVER', 'odds-api.io') in inserted_market_keys
    assert ('OU_2_5', 'UNDER', 'odds-api.io') in inserted_market_keys
    assert ('MATCH_RESULT', 'HOME', 'oddspapi.com') in inserted_market_keys
    assert ('MATCH_RESULT', 'DRAW', 'oddspapi.com') in inserted_market_keys
    assert ('MATCH_RESULT', 'AWAY', 'oddspapi.com') in inserted_market_keys
    assert oddspapi_provider.fetch_calls == [
        _provider_key('oddspapi:fixture-1', 'stake', {'MATCH_RESULT'}),
    ]


def test_refresh_odds_uses_secondary_owner_and_supporting_fallback_for_missing_btts(monkeypatch) -> None:
    db, _, _ = _patch_refresh_dependencies(monkeypatch)
    owner_event = OddsApiEvent(
        event_id='oddspapi:fixture-2',
        home_team_name='Villarreal CF',
        away_team_name='Real Sociedad',
        kickoff_utc=datetime(2026, 3, 20, 20, 0, tzinfo=timezone.utc),
        league_name='Spain - LaLiga',
    )
    fallback_event = OddsApiEvent(
        event_id='soccer_spain_la_liga:fixture-2',
        home_team_name='Villarreal CF',
        away_team_name='Real Sociedad',
        kickoff_utc=datetime(2026, 3, 20, 20, 10, tzinfo=timezone.utc),
        league_name='Spain - LaLiga',
    )
    primary_provider = _StubOddsProvider(events=[])
    oddspapi_provider = _StubOddsProvider(
        events=[owner_event],
        lines_by_key={
            _provider_key('oddspapi:fixture-2', 'betfair', {'OU_2_5', 'BTTS'}): [
                _line(bookmaker='betfair', market_key='OU_2_5', selection='OVER', line=2.5, odds_decimal=1.83),
                _line(bookmaker='betfair', market_key='OU_2_5', selection='UNDER', line=2.5, odds_decimal=2.01),
            ],
        },
    )
    the_odds_provider = _StubOddsProvider(
        events=[fallback_event],
        lines_by_key={
            _provider_key('soccer_spain_la_liga:fixture-2', 'betfair', {'BTTS'}): [
                _line(bookmaker='betfair', market_key='BTTS', selection='YES', line=0.0, odds_decimal=1.66),
                _line(bookmaker='betfair', market_key='BTTS', selection='NO', line=0.0, odds_decimal=2.15),
            ],
        },
    )
    service = IngestService(
        football_provider=_NoopProvider(),  # type: ignore[arg-type]
        odds_provider=primary_provider,  # type: ignore[arg-type]
        odds_secondary_providers=[
            ('oddspapi.com', oddspapi_provider),  # type: ignore[list-item]
            ('the-odds-api.com', the_odds_provider),  # type: ignore[list-item]
        ],
        settings=Settings(ODDS_API_IO_BOOKMAKERS='betfair'),
    )

    counts = service.refresh_odds_stake(
        db,  # type: ignore[arg-type]
        competitions=['PD'],
        markets=['OU_2_5', 'BTTS'],
        window_days=3,
    )

    assert counts == {'PD': 4}
    inserted_market_keys = {(row.market_key, row.selection, row.source) for row in db.added if hasattr(row, 'market_key')}
    assert ('OU_2_5', 'OVER', 'oddspapi.com') in inserted_market_keys
    assert ('OU_2_5', 'UNDER', 'oddspapi.com') in inserted_market_keys
    assert ('BTTS', 'YES', 'the-odds-api.com') in inserted_market_keys
    assert ('BTTS', 'NO', 'the-odds-api.com') in inserted_market_keys
    assert the_odds_provider.fetch_calls == [
        _provider_key('soccer_spain_la_liga:fixture-2', 'betfair', {'BTTS'}),
    ]


def test_refresh_odds_completes_incomplete_match_result_without_duplicate_rows(monkeypatch) -> None:
    db, _, _ = _patch_refresh_dependencies(monkeypatch)
    primary_event = OddsApiEvent(
        event_id='evt-primary',
        home_team_name='Villarreal CF',
        away_team_name='Real Sociedad',
        kickoff_utc=datetime(2026, 3, 20, 20, 0, tzinfo=timezone.utc),
        league_name='Spain - LaLiga',
    )
    fallback_event = OddsApiEvent(
        event_id='oddspapi:fixture-3',
        home_team_name='Villarreal CF',
        away_team_name='Real Sociedad',
        kickoff_utc=datetime(2026, 3, 20, 20, 5, tzinfo=timezone.utc),
        league_name='LaLiga',
    )
    primary_provider = _StubOddsProvider(
        events=[primary_event],
        lines_by_key={
            _provider_key('evt-primary', 'stake', {'MATCH_RESULT'}): [
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=1.9),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.5),
            ],
        },
    )
    oddspapi_provider = _StubOddsProvider(
        events=[fallback_event],
        lines_by_key={
            _provider_key('oddspapi:fixture-3', 'stake', {'MATCH_RESULT'}): [
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=1.91),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.55),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.7),
            ],
        },
    )
    service = IngestService(
        football_provider=_NoopProvider(),  # type: ignore[arg-type]
        odds_provider=primary_provider,  # type: ignore[arg-type]
        odds_secondary_providers=[('oddspapi.com', oddspapi_provider)],  # type: ignore[list-item]
        settings=Settings(ODDS_API_IO_BOOKMAKERS='stake'),
    )

    counts = service.refresh_odds_stake(
        db,  # type: ignore[arg-type]
        competitions=['PD'],
        markets=['MATCH_RESULT'],
        window_days=3,
    )

    assert counts == {'PD': 3}
    inserted_rows = [row for row in db.added if getattr(row, 'market_key', None) == 'MATCH_RESULT']
    assert len(inserted_rows) == 3
    assert {(row.selection, row.source) for row in inserted_rows} == {
        ('HOME', 'odds-api.io'),
        ('DRAW', 'odds-api.io'),
        ('AWAY', 'oddspapi.com'),
    }


def test_refresh_odds_skips_fallback_when_owner_market_is_complete(monkeypatch) -> None:
    db, _, _ = _patch_refresh_dependencies(monkeypatch)
    primary_event = OddsApiEvent(
        event_id='evt-primary',
        home_team_name='Villarreal CF',
        away_team_name='Real Sociedad',
        kickoff_utc=datetime(2026, 3, 20, 20, 0, tzinfo=timezone.utc),
        league_name='Spain - LaLiga',
    )
    fallback_event = OddsApiEvent(
        event_id='oddspapi:fixture-4',
        home_team_name='Villarreal CF',
        away_team_name='Real Sociedad',
        kickoff_utc=datetime(2026, 3, 20, 20, 10, tzinfo=timezone.utc),
        league_name='LaLiga',
    )
    primary_provider = _StubOddsProvider(
        events=[primary_event],
        lines_by_key={
            _provider_key('evt-primary', 'betfair', {'BTTS'}): [
                _line(bookmaker='betfair', market_key='BTTS', selection='YES', line=0.0, odds_decimal=1.66),
                _line(bookmaker='betfair', market_key='BTTS', selection='NO', line=0.0, odds_decimal=2.15),
            ],
        },
    )
    oddspapi_provider = _StubOddsProvider(
        events=[fallback_event],
        lines_by_key={
            _provider_key('oddspapi:fixture-4', 'betfair', {'BTTS'}): [
                _line(bookmaker='betfair', market_key='BTTS', selection='YES', line=0.0, odds_decimal=1.65),
                _line(bookmaker='betfair', market_key='BTTS', selection='NO', line=0.0, odds_decimal=2.16),
            ],
        },
    )
    service = IngestService(
        football_provider=_NoopProvider(),  # type: ignore[arg-type]
        odds_provider=primary_provider,  # type: ignore[arg-type]
        odds_secondary_providers=[('oddspapi.com', oddspapi_provider)],  # type: ignore[list-item]
        settings=Settings(ODDS_API_IO_BOOKMAKERS='betfair'),
    )

    counts = service.refresh_odds_stake(
        db,  # type: ignore[arg-type]
        competitions=['PD'],
        markets=['BTTS'],
        window_days=3,
    )

    assert counts == {'PD': 2}
    assert oddspapi_provider.fetch_calls == []


def test_refresh_odds_prioritizes_zero_bookmakers_before_one_recent(monkeypatch) -> None:
    now = datetime.now(timezone.utc)
    zero_event = OddsApiEvent(
        event_id='evt-zero',
        home_team_name='Zero FC',
        away_team_name='Zero Away',
        kickoff_utc=now + timedelta(hours=2),
        league_name='Spain - LaLiga',
    )
    one_event = OddsApiEvent(
        event_id='evt-one',
        home_team_name='One FC',
        away_team_name='One Away',
        kickoff_utc=now + timedelta(hours=1),
        league_name='Spain - LaLiga',
    )
    zero_match = SimpleNamespace(id=901, kickoff_utc=zero_event.kickoff_utc)
    one_match = SimpleNamespace(id=902, kickoff_utc=one_event.kickoff_utc)
    db = _patch_refresh_routes(
        monkeypatch,
        [
            ('Zero FC', 'Zero Away', zero_match, CompetitionCode.PD.value),
            ('One FC', 'One Away', one_match, CompetitionCode.PD.value),
        ],
    )
    monkeypatch.setattr(
        'app.services.ingest_service._load_latest_api_snapshot_by_match_bookmaker',
        lambda *args, **kwargs: {
            (one_match.id, 'betfair'): now - timedelta(minutes=5),
        },
    )
    provider = _StubOddsProvider(
        events=[one_event, zero_event],
        lines_by_key={
            _provider_key('evt-zero', 'stake', {'MATCH_RESULT'}): [
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=2.0),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.2),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.6),
            ],
            _provider_key('evt-zero', 'betfair', {'MATCH_RESULT'}): [
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=2.1),
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.3),
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.7),
            ],
            _provider_key('evt-one', 'stake', {'MATCH_RESULT'}): [
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=2.0),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.2),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.6),
            ],
            _provider_key('evt-one', 'betfair', {'MATCH_RESULT'}): [
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=2.1),
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.3),
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.7),
            ],
        },
    )
    service = IngestService(
        football_provider=_NoopProvider(),  # type: ignore[arg-type]
        odds_provider=provider,  # type: ignore[arg-type]
        settings=Settings(ODDS_API_IO_BOOKMAKERS='stake,betfair'),
    )

    counts = service.refresh_odds_stake(
        db,  # type: ignore[arg-type]
        competitions=['PD'],
        markets=['MATCH_RESULT'],
        window_days=2,
        max_events_override=1,
    )

    diagnostics = service.consume_diagnostics()
    assert counts == {'PD': 6}
    assert [call[0] for call in provider.fetch_calls] == ['evt-zero', 'evt-zero']
    assert diagnostics['odds-api.io']['baseline_matches_targeted'] == 1
    assert diagnostics['odds-api.io']['baseline_matches_zero_bookmakers'] == 1
    assert diagnostics['odds-api.io']['baseline_matches_deferred'] == 1
    assert diagnostics['odds-api.io']['baseline_missing_bookmaker__stake'] == 1
    assert diagnostics['odds-api.io']['baseline_missing_bookmaker__betfair'] == 1


def test_refresh_odds_prioritizes_one_recent_bookmaker_before_stale(monkeypatch) -> None:
    now = datetime.now(timezone.utc)
    one_event = OddsApiEvent(
        event_id='evt-one',
        home_team_name='One FC',
        away_team_name='One Away',
        kickoff_utc=now + timedelta(hours=2),
        league_name='Spain - LaLiga',
    )
    stale_event = OddsApiEvent(
        event_id='evt-stale',
        home_team_name='Stale FC',
        away_team_name='Stale Away',
        kickoff_utc=now + timedelta(hours=1),
        league_name='Spain - LaLiga',
    )
    one_match = SimpleNamespace(id=903, kickoff_utc=one_event.kickoff_utc)
    stale_match = SimpleNamespace(id=904, kickoff_utc=stale_event.kickoff_utc)
    db = _patch_refresh_routes(
        monkeypatch,
        [
            ('One FC', 'One Away', one_match, CompetitionCode.PD.value),
            ('Stale FC', 'Stale Away', stale_match, CompetitionCode.PD.value),
        ],
    )
    monkeypatch.setattr(
        'app.services.ingest_service._load_latest_api_snapshot_by_match_bookmaker',
        lambda *args, **kwargs: {
            (one_match.id, 'stake'): now - timedelta(minutes=5),
            (stale_match.id, 'stake'): now - timedelta(hours=4),
        },
    )
    provider = _StubOddsProvider(
        events=[stale_event, one_event],
        lines_by_key={
            _provider_key('evt-one', 'stake', {'MATCH_RESULT'}): [
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=2.0),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.2),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.6),
            ],
            _provider_key('evt-one', 'betfair', {'MATCH_RESULT'}): [
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=2.1),
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.3),
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.7),
            ],
            _provider_key('evt-stale', 'stake', {'MATCH_RESULT'}): [
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=2.0),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.2),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.6),
            ],
            _provider_key('evt-stale', 'betfair', {'MATCH_RESULT'}): [
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=2.1),
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.3),
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.7),
            ],
        },
    )
    service = IngestService(
        football_provider=_NoopProvider(),  # type: ignore[arg-type]
        odds_provider=provider,  # type: ignore[arg-type]
        settings=Settings(ODDS_API_IO_BOOKMAKERS='stake,betfair'),
    )

    counts = service.refresh_odds_stake(
        db,  # type: ignore[arg-type]
        competitions=['PD'],
        markets=['MATCH_RESULT'],
        window_days=2,
        max_events_override=1,
    )

    assert counts == {'PD': 6}
    assert [call[0] for call in provider.fetch_calls] == ['evt-one', 'evt-one']


def test_refresh_odds_prioritizes_stale_baseline_before_non_baseline_rest(monkeypatch) -> None:
    now = datetime.now(timezone.utc)
    stale_event = OddsApiEvent(
        event_id='evt-stale',
        home_team_name='Stale FC',
        away_team_name='Stale Away',
        kickoff_utc=now + timedelta(hours=3),
        league_name='England - Premier League',
    )
    future_event = OddsApiEvent(
        event_id='evt-future',
        home_team_name='Future FC',
        away_team_name='Future Away',
        kickoff_utc=now + timedelta(hours=30),
        league_name='England - Premier League',
    )
    stale_match = SimpleNamespace(id=905, kickoff_utc=stale_event.kickoff_utc)
    future_match = SimpleNamespace(id=906, kickoff_utc=future_event.kickoff_utc)
    db = _patch_refresh_routes(
        monkeypatch,
        [
            ('Stale FC', 'Stale Away', stale_match, CompetitionCode.EPL.value),
            ('Future FC', 'Future Away', future_match, CompetitionCode.EPL.value),
        ],
    )
    monkeypatch.setattr(
        'app.services.ingest_service._load_latest_api_snapshot_by_match_bookmaker',
        lambda *args, **kwargs: {
            (stale_match.id, 'betfair'): now - timedelta(hours=4),
        },
    )
    provider = _StubOddsProvider(
        events=[future_event, stale_event],
        lines_by_key={
            _provider_key('evt-stale', 'stake', {'MATCH_RESULT'}): [
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=2.0),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.2),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.6),
            ],
            _provider_key('evt-stale', 'betfair', {'MATCH_RESULT'}): [
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=2.1),
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.3),
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.7),
            ],
            _provider_key('evt-future', 'stake', {'MATCH_RESULT'}): [
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=2.0),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.2),
                _line(bookmaker='stake', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.6),
            ],
            _provider_key('evt-future', 'betfair', {'MATCH_RESULT'}): [
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='HOME', line=0.0, odds_decimal=2.1),
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='DRAW', line=0.0, odds_decimal=3.3),
                _line(bookmaker='betfair', market_key='MATCH_RESULT', selection='AWAY', line=0.0, odds_decimal=3.7),
            ],
        },
    )
    service = IngestService(
        football_provider=_NoopProvider(),  # type: ignore[arg-type]
        odds_provider=provider,  # type: ignore[arg-type]
        settings=Settings(ODDS_API_IO_BOOKMAKERS='stake,betfair'),
    )

    counts = service.refresh_odds_stake(
        db,  # type: ignore[arg-type]
        competitions=['EPL'],
        markets=['MATCH_RESULT'],
        window_days=2,
        max_events_override=1,
    )

    assert counts == {'EPL': 6}
    assert [call[0] for call in provider.fetch_calls] == ['evt-stale', 'evt-stale']


def test_build_diagnostics_summary_uses_stable_keys():
    diagnostics = {
        'football-data.org': {
            'matches_upserted': 10,
            'matches_missing_team_names': 2,
        },
        'odds-api.io': {
            'events_received': 15,
            'events_in_scope': 12,
            'events_matched': 8,
            'team_mapping_not_found': 3,
            'team_mapping_ambiguous': 1,
            'odds_snapshots_inserted': 20,
            'market_unavailable': 4,
            'bookmaker_empty_payload': 6,
            'provider_request_failure': 2,
            'events_partial_insertion': 3,
            'baseline_matches_targeted': 4,
            'baseline_matches_zero_bookmakers': 2,
            'baseline_matches_one_bookmaker': 1,
            'baseline_matches_stale': 1,
            'baseline_matches_deferred': 3,
            'discard_mapping_failure': 2,
            'discard_match_link_missing': 1,
            'discard_no_odds_payload': 1,
            'discard_no_requested_market_lines': 1,
            'rate_limited_runs': 1,
            'markets_requested_active': 5,
            'markets_requested_disabled': 2,
            'markets_requested_unknown': 1,
            'events_with_market__ou_2_5': 4,
            'events_with_market__btts': 2,
            'events_inserted_market__ou_2_5': 3,
            'events_with_bookmaker__stake': 6,
            'events_inserted_bookmaker__stake': 5,
        },
        'understat': {
            'rows_received': 9,
            'rows_applied': 6,
        },
        'sportmonks': {
            'rows_received': 12,
            'rows_applied': 7,
            'raw_rows_upserted': 12,
            'metric_rows_upserted': 36,
        },
    }

    summary = build_diagnostics_summary(diagnostics)
    assert summary['football_matches_upserted'] == 10
    assert summary['football_matches_missing_team_names'] == 2
    assert summary['odds_events_received'] == 15
    assert summary['odds_events_in_scope'] == 12
    assert summary['odds_events_matched'] == 8
    assert summary['odds_team_mapping_not_found'] == 3
    assert summary['odds_team_mapping_ambiguous'] == 1
    assert summary['odds_snapshots_inserted'] == 20
    assert summary['odds_discard_total'] == 5
    assert summary['odds_market_unavailable'] == 4
    assert summary['odds_bookmaker_empty_payload'] == 6
    assert summary['odds_provider_request_failures'] == 2
    assert summary['odds_events_partial_insertion'] == 3
    assert summary['odds_markets_requested_active'] == 5
    assert summary['odds_markets_requested_disabled'] == 2
    assert summary['odds_markets_requested_unknown'] == 1
    assert summary['odds_baseline_matches_targeted'] == 4
    assert summary['odds_baseline_matches_zero_bookmakers'] == 2
    assert summary['odds_baseline_matches_one_bookmaker'] == 1
    assert summary['odds_baseline_matches_stale'] == 1
    assert summary['odds_baseline_matches_deferred'] == 3
    assert summary['odds_markets_with_payload'] == 2
    assert summary['odds_markets_inserted'] == 1
    assert summary['odds_bookmakers_with_payload'] == 1
    assert summary['odds_bookmakers_inserted'] == 1
    assert summary['understat_rows_received'] == 9
    assert summary['understat_rows_applied'] == 6
    assert summary['sportmonks_rows_received'] == 12
    assert summary['sportmonks_rows_applied'] == 7
    assert summary['sportmonks_raw_rows_upserted'] == 12
    assert summary['sportmonks_metric_rows_upserted'] == 36


def test_build_diagnostics_catalog_v1_contains_expected_keys_and_patterns():
    catalog = build_diagnostics_catalog('v1')
    assert catalog['diagnostics_version'] == 'v1'

    stable_keys = catalog['stable_summary_keys']
    assert isinstance(stable_keys, list)
    key_names = {item['key'] for item in stable_keys}
    assert 'odds_discard_total' in key_names
    assert 'odds_baseline_matches_targeted' in key_names
    assert 'understat_rows_applied' in key_names
    assert 'sportmonks_rows_applied' in key_names

    raw_patterns = catalog['raw_dynamic_key_patterns']
    assert isinstance(raw_patterns, list)
    assert 'events_with_market__{market}' in raw_patterns
    assert 'events_inserted_bookmaker__{bookmaker}' in raw_patterns
    assert 'discard_market_disabled__{market}' in raw_patterns
    assert 'market_unavailable__{market}' in raw_patterns
    assert 'bookmaker_empty_payload__{bookmaker}' in raw_patterns
    assert 'baseline_missing_bookmaker__{bookmaker}' in raw_patterns


def test_build_diagnostics_catalog_rejects_unsupported_version():
    try:
        build_diagnostics_catalog('v2')
        assert False, 'Expected ValueError for unsupported catalog version'
    except ValueError as exc:
        assert 'Unsupported diagnostics catalog version' in str(exc)


def test_resolve_requested_market_keys_splits_active_disabled_and_unknown():
    settings = Settings(
        EXPERIMENTAL_MARKETS_ENABLED=False,
        EXPERIMENTAL_MARKETS='CORNERS_OU_9_5,CARDS_OU_4_5',
    )
    active, disabled, unknown = resolve_requested_market_keys(
        ['OU_2_5', 'corners_ou_9_5', 'UNKNOWN_MARKET'],
        settings=settings,
    )
    assert active == {'OU_2_5'}
    assert 'CORNERS_OU_9_5' in disabled
    assert disabled['CORNERS_OU_9_5'] == 'experimental_feature_flag_disabled'
    assert unknown == {'UNKNOWN_MARKET'}


def test_resolve_requested_market_keys_blocks_experimental_without_readiness_evidence():
    settings = Settings(
        EXPERIMENTAL_MARKETS_ENABLED=True,
        EXPERIMENTAL_MARKETS='CORNERS_OU_9_5',
    )
    active, disabled, unknown = resolve_requested_market_keys(
        ['CORNERS_OU_9_5', 'CARDS_OU_4_5'],
        settings=settings,
    )
    assert active == {'CORNERS_OU_9_5'}
    assert 'CARDS_OU_4_5' in disabled
    assert disabled['CARDS_OU_4_5'] == 'market_not_listed_in_experimental_config'
    assert unknown == set()


def test_resolve_requested_market_keys_allows_experimental_when_readiness_passes():
    settings = Settings(
        EXPERIMENTAL_MARKETS_ENABLED=True,
        EXPERIMENTAL_MARKETS='CORNERS_OU_9_5',
    )
    active, disabled, unknown = resolve_requested_market_keys(
        ['CORNERS_OU_9_5'],
        settings=settings,
        readiness_evidence={
            'CORNERS_OU_9_5': {
                'ingest_runs_with_market_snapshots': 1,
                'pricing_runs_with_market': 1,
                'settlement_runs_with_market': 1,
            }
        },
    )
    assert active == {'CORNERS_OU_9_5'}
    assert disabled == {}
    assert unknown == set()


def test_resolve_sportmonks_fetch_window_uses_incremental_lookback_days():
    service = IngestService(
        football_provider=_NoopProvider(),  # type: ignore[arg-type]
        odds_provider=_NoopProvider(),  # type: ignore[arg-type]
        settings=Settings(
            ODDS_API_IO_BOOKMAKERS='stake',
            SPORTMONKS_INCREMENTAL_LOOKBACK_DAYS=21,
        ),
    )
    db = _DummyScalarValueDB(datetime(2026, 3, 10, 20, 0, tzinfo=timezone.utc))

    fetch_from, fetch_to = service._resolve_sportmonks_fetch_window(
        db,  # type: ignore[arg-type]
        competition_code='PD',
        season=2025,
        incremental=True,
        incremental_lookback_days=21,
    )

    assert fetch_from == date(2026, 2, 17)
    assert fetch_to == date(2026, 7, 15)
