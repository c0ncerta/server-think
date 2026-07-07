import argparse
import time

from app.config import settings
from app.db import SessionLocal, init_db
from app.services.cleanup_service import cleanup_expired_jobs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Cleanup old MoneyPrinter SaaS jobs.")
    parser.add_argument(
        "--run-once",
        action="store_true",
        help="Execute one cleanup pass and exit.",
    )
    return parser.parse_args()


def run_cleanup_once() -> None:
    with SessionLocal() as db:
        result = cleanup_expired_jobs(db)
    print(
        f"Cleanup complete. deleted_jobs={result.deleted_jobs} "
        f"deleted_directories={result.deleted_directories}"
    )


def main() -> None:
    args = parse_args()
    init_db()

    if args.run_once:
        run_cleanup_once()
        return

    while True:
        run_cleanup_once()
        time.sleep(settings.cleanup_interval_seconds)


if __name__ == "__main__":
    main()
