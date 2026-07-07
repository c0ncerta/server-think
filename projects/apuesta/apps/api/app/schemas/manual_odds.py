from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import BookmakerKey, MarketKey, Selection

_MANUAL_ODDS_OU_LINE_BY_MARKET: dict[MarketKey, float] = {
    MarketKey.OU_0_5: 0.5,
    MarketKey.OU_1_5: 1.5,
    MarketKey.OU_2_5: 2.5,
    MarketKey.OU_3_5: 3.5,
    MarketKey.OU_4_5: 4.5,
    MarketKey.CORNERS_OU_9_5: 9.5,
    MarketKey.CARDS_OU_4_5: 4.5,
}

_MANUAL_ODDS_SELECTIONS_BY_MARKET: dict[MarketKey, set[Selection]] = {
    MarketKey.OU_0_5: {Selection.OVER, Selection.UNDER},
    MarketKey.OU_1_5: {Selection.OVER, Selection.UNDER},
    MarketKey.OU_2_5: {Selection.OVER, Selection.UNDER},
    MarketKey.OU_3_5: {Selection.OVER, Selection.UNDER},
    MarketKey.OU_4_5: {Selection.OVER, Selection.UNDER},
    MarketKey.CORNERS_OU_9_5: {Selection.OVER, Selection.UNDER},
    MarketKey.CARDS_OU_4_5: {Selection.OVER, Selection.UNDER},
    MarketKey.MATCH_RESULT: {Selection.HOME, Selection.DRAW, Selection.AWAY},
    MarketKey.BTTS: {Selection.YES, Selection.NO},
}


class ManualOddsEntry(BaseModel):
    model_config = ConfigDict(extra='forbid')
    selection: Selection
    odds_decimal: float = Field(gt=1)


class ManualOddsCreateRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    match_id: int = Field(gt=0)
    bookmaker: BookmakerKey = BookmakerKey.winamax_es
    market_key: MarketKey = MarketKey.OU_2_5
    line: float | None = Field(default=None)
    entries: list[ManualOddsEntry] = Field(default_factory=list, max_length=3)
    odd_over: float | None = Field(default=None, gt=1)
    odd_under: float | None = Field(default=None, gt=1)
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode='after')
    def validate_by_market(self) -> 'ManualOddsCreateRequest':
        expected_selections = _MANUAL_ODDS_SELECTIONS_BY_MARKET[self.market_key]
        is_ou_market = self.market_key in _MANUAL_ODDS_OU_LINE_BY_MARKET

        if (self.odd_over is None) != (self.odd_under is None):
            raise ValueError('odd_over and odd_under must be provided together.')
        if not is_ou_market and (self.odd_over is not None or self.odd_under is not None):
            raise ValueError('odd_over/odd_under are only valid for OU markets.')

        normalized_entries = list(self.entries)
        if not normalized_entries and is_ou_market and self.odd_over is not None and self.odd_under is not None:
            normalized_entries = [
                ManualOddsEntry(selection=Selection.OVER, odds_decimal=float(self.odd_over)),
                ManualOddsEntry(selection=Selection.UNDER, odds_decimal=float(self.odd_under)),
            ]

        if not normalized_entries:
            raise ValueError('entries cannot be empty for manual odds payload.')

        selected = [entry.selection for entry in normalized_entries]
        if len(set(selected)) != len(selected):
            raise ValueError('entries contain duplicate selections.')
        if set(selected) != expected_selections:
            expected = ', '.join(sorted(selection.value for selection in expected_selections))
            got = ', '.join(sorted(selection.value for selection in set(selected)))
            raise ValueError(f'entries selections must be exactly [{expected}] for {self.market_key.value}; got [{got}].')

        if is_ou_market:
            expected_line = _MANUAL_ODDS_OU_LINE_BY_MARKET[self.market_key]
            resolved_line = expected_line if self.line is None else float(self.line)
            if abs(resolved_line - expected_line) > 1e-9:
                raise ValueError(f'line must be {expected_line} for market {self.market_key.value}.')
            self.line = expected_line
        else:
            resolved_line = 0.0 if self.line is None else float(self.line)
            if abs(resolved_line) > 1e-9:
                raise ValueError(f'line must be 0 for market {self.market_key.value}.')
            self.line = 0.0

        self.entries = normalized_entries
        return self


class ManualOddsCreateResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    created_rows: int
    entered_at: datetime


class ManualOddsItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    match_id: int = Field(gt=0)
    bookmaker: BookmakerKey
    market_key: MarketKey
    selection: Selection
    line: float
    odds_decimal: float = Field(gt=1)
    entered_at: datetime
    note: str | None = None


class ManualOddsListResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    items: list[ManualOddsItem] = Field(default_factory=list)


__all__ = [
    'ManualOddsCreateRequest',
    'ManualOddsCreateResponse',
    'ManualOddsEntry',
    'ManualOddsItem',
    'ManualOddsListResponse',
]
