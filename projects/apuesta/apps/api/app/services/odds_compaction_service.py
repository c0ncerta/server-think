"""Compaction helpers for historical odds snapshots."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(slots=True)
class OddsCompactionResult:
    retention_days: int
    keep_per_key: int
    cutoff_utc: datetime
    dry_run: bool
    matched_rows: int
    deleted_rows: int


def compact_odds_snapshots(
    db: Session,
    *,
    retention_days: int,
    keep_per_key: int,
    dry_run: bool = False,
    now_utc: datetime | None = None,
) -> OddsCompactionResult:
    """Delete old odds snapshots while keeping the latest N rows per key+source."""
    normalized_retention = _normalize_positive_int(retention_days, name='retention_days')
    normalized_keep = _normalize_positive_int(keep_per_key, name='keep_per_key')
    now = now_utc.astimezone(timezone.utc) if now_utc is not None else datetime.now(timezone.utc)
    cutoff = now - timedelta(days=normalized_retention)

    ranked_cte = text(
        """
        WITH ranked AS (
            SELECT
                id,
                ROW_NUMBER() OVER (
                    PARTITION BY match_id, bookmaker, market_key, selection, line, source
                    ORDER BY captured_at DESC, id DESC
                ) AS rn
            FROM odds_snapshots
            WHERE captured_at < :cutoff_utc
        )
        SELECT COUNT(*) AS rows_to_delete
        FROM ranked
        WHERE rn > :keep_per_key
        """
    )
    matched_rows = int(
        db.execute(
            ranked_cte,
            {'cutoff_utc': cutoff, 'keep_per_key': normalized_keep},
        ).scalar_one()
    )

    deleted_rows = 0
    if not dry_run and matched_rows > 0:
        delete_stmt = text(
            """
            WITH ranked AS (
                SELECT
                    id,
                    ROW_NUMBER() OVER (
                        PARTITION BY match_id, bookmaker, market_key, selection, line, source
                        ORDER BY captured_at DESC, id DESC
                    ) AS rn
                FROM odds_snapshots
                WHERE captured_at < :cutoff_utc
            )
            DELETE FROM odds_snapshots
            WHERE id IN (
                SELECT id FROM ranked WHERE rn > :keep_per_key
            )
            """
        )
        result = db.execute(
            delete_stmt,
            {'cutoff_utc': cutoff, 'keep_per_key': normalized_keep},
        )
        raw_rowcount = result.rowcount
        # SQLite may return -1 for DELETE rowcount with CTEs; use the pre-count.
        if raw_rowcount is None or raw_rowcount < 0:
            deleted_rows = matched_rows
        else:
            deleted_rows = int(raw_rowcount)

    return OddsCompactionResult(
        retention_days=normalized_retention,
        keep_per_key=normalized_keep,
        cutoff_utc=cutoff,
        dry_run=bool(dry_run),
        matched_rows=matched_rows,
        deleted_rows=deleted_rows,
    )


def _normalize_positive_int(value: int | Any, *, name: str) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'Invalid {name}: {value!r}') from None
    if parsed < 1:
        raise ValueError(f'{name} must be >= 1, got {parsed}')
    return parsed
