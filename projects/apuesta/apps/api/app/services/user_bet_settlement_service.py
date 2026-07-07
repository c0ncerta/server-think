"""User bet settlement service used by scheduler and API layers."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Match, MatchStatus, UserBet
from app.services.evaluation_service import settle_selection_decision

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class UserBetSettlementResult:
    settled_count: int = 0
    skipped_by_reason: dict[str, int] = field(default_factory=dict)


def settle_pending_user_bets(db: Session) -> UserBetSettlementResult:
    """Settle pending user bets for matches with a final score.

    The operation is idempotent because it only touches rows where `settled` is false.
    Bets that cannot yet be settled keep `settled = false` and receive/update `skip_reason`.
    """
    unsettled = db.scalars(
        select(UserBet).where(UserBet.settled == False)  # noqa: E712
    ).all()
    if not unsettled:
        return UserBetSettlementResult()

    match_ids = list({bet.match_id for bet in unsettled})
    matches = db.scalars(select(Match).where(Match.id.in_(match_ids))).all()
    match_map = {match.id: match for match in matches}
    now_utc = datetime.now(timezone.utc)
    settled_count = 0
    skipped_by_reason: dict[str, int] = {}
    dirty = False

    for bet in unsettled:
        match = match_map.get(bet.match_id)
        if match is None:
            _set_skip_reason(bet, 'match_not_found')
            skipped_by_reason['match_not_found'] = skipped_by_reason.get('match_not_found', 0) + 1
            dirty = True
            continue

        if match.status != MatchStatus.FINISHED:
            continue

        if match.home_goals is None or match.away_goals is None:
            _set_skip_reason(bet, 'missing_final_score')
            skipped_by_reason['missing_final_score'] = skipped_by_reason.get('missing_final_score', 0) + 1
            dirty = True
            continue

        decision = settle_selection_decision(
            market_key=bet.market,
            selection=bet.selection,
            line=None,
            home_goals=match.home_goals,
            away_goals=match.away_goals,
        )

        if decision.settled:
            bet.settled = True
            bet.won = decision.won
            bet.home_goals = match.home_goals
            bet.away_goals = match.away_goals
            bet.settled_at = now_utc
            bet.profit = bet.stake * (bet.odds - 1) if decision.won else -bet.stake
            bet.skip_reason = None
            settled_count += 1
            dirty = True
            continue

        if decision.skip_reason:
            _set_skip_reason(bet, decision.skip_reason)
            skipped_by_reason[decision.skip_reason] = skipped_by_reason.get(decision.skip_reason, 0) + 1
            dirty = True

    if dirty:
        db.commit()

    if settled_count > 0 or skipped_by_reason:
        logger.info(
            'user bet settlement completed settled=%s skipped=%s',
            settled_count,
            skipped_by_reason,
        )

    return UserBetSettlementResult(
        settled_count=settled_count,
        skipped_by_reason=dict(sorted(skipped_by_reason.items())),
    )


def _set_skip_reason(bet: UserBet, reason: str) -> None:
    if bet.skip_reason != reason:
        bet.skip_reason = reason
