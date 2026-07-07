from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.settings import get_settings
from app.database import get_db
from app.dependencies import verify_admin
from app.models import Competition, Match, OddsManual, Selection
from app.schemas import (
    BookmakerKey,
    CompetitionCode,
    ManualOddsCreateRequest,
    ManualOddsCreateResponse,
    ManualOddsItem,
    ManualOddsListResponse,
)

router = APIRouter(prefix='/api/v1', tags=['manual-odds'])


@router.get('/manual-odds', response_model=ManualOddsListResponse)
def list_manual_odds(
    competition: CompetitionCode | None = Query(default=None),
    from_: datetime | None = Query(default=None, alias='from'),
    to: datetime | None = Query(default=None),
    bookmaker: BookmakerKey = Query(default=BookmakerKey.winamax_es),
    match_id: int | None = Query(default=None, gt=0),
    _: None = Depends(verify_admin),
    db: Session = Depends(get_db),
) -> ManualOddsListResponse:
    stmt = (
        select(
            OddsManual.match_id,
            OddsManual.bookmaker,
            OddsManual.market_key,
            OddsManual.selection,
            OddsManual.line,
            OddsManual.odds_decimal,
            OddsManual.entered_at,
            OddsManual.note,
        )
        .join(Match, Match.id == OddsManual.match_id)
        .where(OddsManual.bookmaker == bookmaker.value)
    )
    if competition is not None:
        stmt = stmt.join(Competition, Competition.id == Match.competition_id).where(Competition.code == competition.value)
    if from_ is not None:
        stmt = stmt.where(Match.kickoff_utc >= from_)
    if to is not None:
        stmt = stmt.where(Match.kickoff_utc <= to)
    if match_id is not None:
        stmt = stmt.where(OddsManual.match_id == match_id)

    stmt = stmt.order_by(
        OddsManual.match_id.asc(),
        OddsManual.market_key.asc(),
        OddsManual.selection.asc(),
    )
    rows = db.execute(stmt).all()

    items = [
        ManualOddsItem(
            match_id=int(row.match_id),
            bookmaker=row.bookmaker,
            market_key=row.market_key,
            selection=row.selection.value if isinstance(row.selection, Selection) else row.selection,
            line=float(row.line),
            odds_decimal=float(row.odds_decimal),
            entered_at=row.entered_at,
            note=row.note,
        )
        for row in rows
    ]
    return ManualOddsListResponse(items=items)


@router.post('/manual-odds', response_model=ManualOddsCreateResponse)
def create_manual_odds(
    payload: ManualOddsCreateRequest,
    _: None = Depends(verify_admin),
    db: Session = Depends(get_db),
) -> ManualOddsCreateResponse:
    settings = get_settings()
    if not settings.MANUAL_ODDS_ENABLED:
        raise HTTPException(status_code=503, detail='Manual odds are temporarily disabled.')

    if payload.bookmaker != BookmakerKey.winamax_es:
        raise HTTPException(status_code=422, detail='Only winamax_es is supported for manual odds.')

    match = db.scalar(select(Match).where(Match.id == payload.match_id).limit(1))
    if match is None:
        raise HTTPException(status_code=404, detail='Match not found.')

    entered_at = datetime.now(timezone.utc)
    line = float(payload.line if payload.line is not None else 0.0)

    for entry in payload.entries:
        stmt = (
            pg_insert(OddsManual)
            .values(
                match_id=payload.match_id,
                bookmaker=payload.bookmaker.value,
                market_key=payload.market_key.value,
                selection=Selection(entry.selection.value),
                line=line,
                odds_decimal=entry.odds_decimal,
                entered_at=entered_at,
                note=payload.note,
            )
            .on_conflict_do_update(
                constraint='uq_odds_manual_match_book_market_sel_line',
                set_={
                    'odds_decimal': entry.odds_decimal,
                    'entered_at': entered_at,
                    'note': payload.note,
                },
            )
        )
        db.execute(stmt)

    db.commit()

    return ManualOddsCreateResponse(created_rows=len(payload.entries), entered_at=entered_at)
