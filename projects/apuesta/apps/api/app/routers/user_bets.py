"""User bets — persistence and auto-settlement P&L."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import verify_admin
from app.models import Match, MatchStatus, UserBet
from app.schemas import (
    UserBetOut,
    UserBetsCreateRequest,
    UserBetsCreateResponse,
    UserBetsListResponse,
    UserBetsPnLResponse,
    UserBetsPnLSummary,
)
from app.services.user_bet_settlement_service import settle_pending_user_bets

logger = logging.getLogger(__name__)

router = APIRouter(prefix='/api/v1', tags=['user-bets'])


def _row_to_out(row: UserBet) -> UserBetOut:
    return UserBetOut(
        id=row.id,
        confirmation_id=row.confirmation_id,
        match_id=row.match_id,
        home_team=row.home_team,
        away_team=row.away_team,
        kickoff_utc=row.kickoff_utc,
        market=row.market,
        selection=row.selection,
        odds=row.odds,
        fair_odds=row.fair_odds,
        ev_pct=row.ev_pct,
        edge_pct=row.edge_pct,
        confidence=row.confidence,
        stake=row.stake,
        confirmed_at=row.confirmed_at,
        settled=row.settled,
        won=row.won,
        home_goals=row.home_goals,
        away_goals=row.away_goals,
        settled_at=row.settled_at,
        profit=row.profit,
        skip_reason=row.skip_reason,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post('/user-bets', response_model=UserBetsCreateResponse)
def create_user_bets(
    payload: UserBetsCreateRequest,
    db: Session = Depends(get_db),
    _admin: None = Depends(verify_admin),
) -> UserBetsCreateResponse:
    """Persist confirmed bets from the bet slip."""
    now_utc = datetime.now(timezone.utc)
    match_ids = list({item.match_id for item in payload.items})
    matches = db.scalars(select(Match).where(Match.id.in_(match_ids))).all()
    match_map = {m.id: m for m in matches}
    missing = set(match_ids) - set(match_map)
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f'Match IDs not found: {sorted(missing)}',
        )

    rows = []
    for item in payload.items:
        match = match_map[item.match_id]
        if match.kickoff_utc <= now_utc:
            raise HTTPException(
                status_code=422,
                detail=f'match {item.match_id} already started at {match.kickoff_utc.isoformat()}',
            )
        if abs((item.kickoff_utc - match.kickoff_utc).total_seconds()) > 60:
            raise HTTPException(
                status_code=422,
                detail=f'kickoff_utc mismatch for match {item.match_id}: '
                       f'expected {match.kickoff_utc.isoformat()}, '
                       f'got {item.kickoff_utc.isoformat()}.',
            )
        row = UserBet(
            confirmation_id=payload.confirmation_id,
            match_id=item.match_id,
            home_team=item.home_team,
            away_team=item.away_team,
            kickoff_utc=item.kickoff_utc,
            market=item.market,
            selection=item.selection,
            odds=item.odds,
            fair_odds=item.fair_odds,
            ev_pct=item.ev_pct,
            edge_pct=item.edge_pct,
            confidence=item.confidence,
            stake=item.stake,
            confirmed_at=payload.confirmed_at,
        )
        rows.append(row)

    try:
        db.add_all(rows)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        logger.warning(
            'user_bets_persist_failed confirmation_id=%s detail=%s',
            payload.confirmation_id,
            getattr(exc.orig, 'args', [str(exc)])[0],
        )
        raise HTTPException(
            status_code=422,
            detail='user_bets payload violates persistence constraints.',
        ) from exc

    return UserBetsCreateResponse(
        confirmation_id=payload.confirmation_id,
        created_count=len(rows),
        confirmed_at=payload.confirmed_at,
    )


@router.get('/user-bets', response_model=UserBetsListResponse)
def list_user_bets(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    status: Literal['all', 'pending', 'settled'] = Query(default='all'),
    db: Session = Depends(get_db),
) -> UserBetsListResponse:
    """List user bets filtered by lifecycle state."""
    stmt = select(UserBet)
    count_stmt = select(func.count()).select_from(UserBet)
    if status == 'pending':
        stmt = stmt.where(UserBet.settled == False)  # noqa: E712
        count_stmt = count_stmt.where(UserBet.settled == False)  # noqa: E712
    elif status == 'settled':
        stmt = stmt.where(UserBet.settled == True)  # noqa: E712
        count_stmt = count_stmt.where(UserBet.settled == True)  # noqa: E712

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt
        .order_by(UserBet.confirmed_at.desc(), UserBet.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    return UserBetsListResponse(
        items=[_row_to_out(r) for r in rows],
        total=total,
    )


@router.get('/user-bets/pnl', response_model=UserBetsPnLResponse)
def user_bets_pnl(
    db: Session = Depends(get_db),
) -> UserBetsPnLResponse:
    """P&L summary based on current persisted settlement state."""

    all_bets = db.scalars(select(UserBet).order_by(UserBet.confirmed_at.desc())).all()

    total_bets = len(all_bets)
    settled = [b for b in all_bets if b.settled]
    pending = [b for b in all_bets if not b.settled]
    wins = [b for b in settled if b.won is True]
    losses = [b for b in settled if b.won is False]

    total_staked = sum(b.stake for b in all_bets)
    total_profit = sum(b.profit or 0.0 for b in settled)
    profits = [b.profit or 0.0 for b in settled]

    summary = UserBetsPnLSummary(
        total_bets=total_bets,
        settled_bets=len(settled),
        pending_bets=len(pending),
        wins=len(wins),
        losses=len(losses),
        win_rate=(len(wins) / len(settled) * 100) if settled else 0.0,
        total_staked=total_staked,
        total_profit=total_profit,
        roi_pct=(total_profit / total_staked * 100) if total_staked > 0 else 0.0,
        best_profit=max(profits) if profits else 0.0,
        worst_loss=min(profits) if profits else 0.0,
    )

    return UserBetsPnLResponse(summary=summary)


@router.post('/user-bets/settle')
def settle_user_bets(
    db: Session = Depends(get_db),
    _admin: None = Depends(verify_admin),
) -> dict[str, object]:
    """Manual settlement trigger for operational use and tests."""
    result = settle_pending_user_bets(db)
    return {
        'settled_count': result.settled_count,
        'skipped_by_reason': result.skipped_by_reason,
    }
