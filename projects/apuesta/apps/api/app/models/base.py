from __future__ import annotations

import enum

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class MatchStatus(str, enum.Enum):
    SCHEDULED = 'SCHEDULED'
    FINISHED = 'FINISHED'
    POSTPONED = 'POSTPONED'


class Selection(str, enum.Enum):
    OVER = 'OVER'
    UNDER = 'UNDER'
    HOME = 'HOME'
    DRAW = 'DRAW'
    AWAY = 'AWAY'
    YES = 'YES'
    NO = 'NO'


class TwoWaySelection(str, enum.Enum):
    OVER = 'OVER'
    UNDER = 'UNDER'


__all__ = ['Base', 'MatchStatus', 'Selection', 'TwoWaySelection']
