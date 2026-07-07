from __future__ import annotations

import argparse
import json
from datetime import timezone
from pathlib import Path

from app.core.settings import get_settings
from app.database import SessionLocal
from app.services.odds_compaction_service import compact_odds_snapshots


def _parse_args() -> argparse.Namespace:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description='Compact historical odds snapshots while preserving the latest rows per key/source.',
    )
    parser.add_argument(
        '--retention-days',
        type=int,
        default=settings.ODDS_SNAPSHOTS_COMPACTION_RETENTION_DAYS,
        help='Compact only rows older than this many days.',
    )
    parser.add_argument(
        '--keep-per-key',
        type=int,
        default=settings.ODDS_SNAPSHOTS_COMPACTION_KEEP_PER_KEY,
        help='Rows to keep per (match,bookmaker,market,selection,line,source).',
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Only report rows that would be deleted.',
    )
    parser.add_argument(
        '--output-json',
        type=str,
        default=None,
        help='Optional path to write summary as JSON.',
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    with SessionLocal() as db:
        result = compact_odds_snapshots(
            db,
            retention_days=args.retention_days,
            keep_per_key=args.keep_per_key,
            dry_run=args.dry_run,
        )
        if not result.dry_run and result.deleted_rows > 0:
            db.commit()

    payload = {
        'retention_days': result.retention_days,
        'keep_per_key': result.keep_per_key,
        'cutoff_utc': result.cutoff_utc.astimezone(timezone.utc).isoformat(),
        'dry_run': result.dry_run,
        'matched_rows': result.matched_rows,
        'deleted_rows': result.deleted_rows,
    }

    print(
        'Odds snapshots compaction summary: '
        f"retention_days={payload['retention_days']} "
        f"keep_per_key={payload['keep_per_key']} "
        f"cutoff={payload['cutoff_utc']} "
        f"dry_run={payload['dry_run']} "
        f"matched={payload['matched_rows']} "
        f"deleted={payload['deleted_rows']}"
    )

    if args.output_json:
        output_path = Path(args.output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2), encoding='utf-8')
        print(f'Compaction summary written to: {output_path}')

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
