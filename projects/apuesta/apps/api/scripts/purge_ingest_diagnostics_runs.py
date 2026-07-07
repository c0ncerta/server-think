from __future__ import annotations

import argparse
import json
from datetime import timezone
from pathlib import Path

from app.core.settings import get_settings
from app.database import SessionLocal
from app.services.ingest_observability_service import purge_ingest_diagnostics_runs


def _parse_args() -> argparse.Namespace:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description='Purge ingest diagnostics runs older than retention window.',
    )
    parser.add_argument(
        '--retention-days',
        type=int,
        default=settings.INGEST_DIAGNOSTICS_RETENTION_DAYS,
        help='Keep only runs within this many days. Default from settings.',
    )
    parser.add_argument(
        '--diagnostics-version',
        type=str,
        default=None,
        help='Optional diagnostics version filter (e.g. v1).',
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Only report matched rows; do not delete.',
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
        result = purge_ingest_diagnostics_runs(
            db,
            retention_days=args.retention_days,
            diagnostics_version=args.diagnostics_version,
            dry_run=args.dry_run,
        )
        if not result.dry_run and result.deleted_rows > 0:
            db.commit()

    payload = {
        'retention_days': result.retention_days,
        'cutoff_utc': result.cutoff_utc.astimezone(timezone.utc).isoformat(),
        'diagnostics_version': result.diagnostics_version,
        'dry_run': result.dry_run,
        'matched_rows': result.matched_rows,
        'deleted_rows': result.deleted_rows,
    }

    print(
        'Ingest diagnostics purge summary: '
        f"retention_days={payload['retention_days']} "
        f"cutoff={payload['cutoff_utc']} "
        f"version={payload['diagnostics_version'] or 'ALL'} "
        f"dry_run={payload['dry_run']} "
        f"matched={payload['matched_rows']} "
        f"deleted={payload['deleted_rows']}"
    )

    if args.output_json:
        output_path = Path(args.output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2), encoding='utf-8')
        print(f'Purge summary written to: {output_path}')

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
