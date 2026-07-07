from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import ManualOddsCreateRequest, Selection


def test_manual_odds_request_accepts_ou_entries() -> None:
    payload = ManualOddsCreateRequest(
        match_id=7,
        market_key='OU_2_5',
        line=2.5,
        entries=[
            {'selection': 'OVER', 'odds_decimal': 1.95},
            {'selection': 'UNDER', 'odds_decimal': 1.88},
        ],
    )
    assert payload.line == 2.5
    assert {entry.selection for entry in payload.entries} == {Selection.OVER, Selection.UNDER}


def test_manual_odds_request_supports_legacy_ou_shape() -> None:
    payload = ManualOddsCreateRequest(
        match_id=8,
        market_key='OU_3_5',
        odd_over=2.2,
        odd_under=1.7,
    )
    assert payload.line == 3.5
    assert len(payload.entries) == 2
    assert {entry.selection for entry in payload.entries} == {Selection.OVER, Selection.UNDER}


def test_manual_odds_request_rejects_wrong_ou_line() -> None:
    with pytest.raises(ValidationError):
        ManualOddsCreateRequest(
            match_id=9,
            market_key='OU_1_5',
            line=2.5,
            entries=[
                {'selection': 'OVER', 'odds_decimal': 1.6},
                {'selection': 'UNDER', 'odds_decimal': 2.2},
            ],
        )


def test_manual_odds_request_requires_full_match_result_selections() -> None:
    with pytest.raises(ValidationError):
        ManualOddsCreateRequest(
            match_id=10,
            market_key='MATCH_RESULT',
            entries=[
                {'selection': 'HOME', 'odds_decimal': 2.1},
                {'selection': 'AWAY', 'odds_decimal': 3.3},
            ],
        )


def test_manual_odds_request_accepts_btts_and_normalizes_line_to_zero() -> None:
    payload = ManualOddsCreateRequest(
        match_id=11,
        market_key='BTTS',
        entries=[
            {'selection': 'YES', 'odds_decimal': 1.92},
            {'selection': 'NO', 'odds_decimal': 1.9},
        ],
    )
    assert payload.line == 0.0
    assert {entry.selection for entry in payload.entries} == {Selection.YES, Selection.NO}


def test_manual_odds_request_rejects_odd_over_for_non_ou_market() -> None:
    with pytest.raises(ValidationError):
        ManualOddsCreateRequest(
            match_id=12,
            market_key='BTTS',
            odd_over=1.8,
            odd_under=2.0,
            entries=[
                {'selection': 'YES', 'odds_decimal': 1.92},
                {'selection': 'NO', 'odds_decimal': 1.9},
            ],
        )
