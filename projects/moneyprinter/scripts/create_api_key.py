import argparse
import sys
from pathlib import Path

from sqlalchemy import select


ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.db import SessionLocal, init_db
from app.models import APIKey, Tenant
from app.security import generate_api_key, get_key_prefix, hash_api_key


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create a tenant API key for MoneyPrinter SaaS.")
    parser.add_argument("tenant_name", help="Tenant display name.")
    parser.add_argument(
        "--description",
        default=None,
        help="Optional description for the API key.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    init_db()

    raw_key = generate_api_key()
    key_hash = hash_api_key(raw_key)
    key_prefix = get_key_prefix(raw_key)

    with SessionLocal() as db:
        tenant = db.scalars(select(Tenant).where(Tenant.name == args.tenant_name)).first()
        if tenant is None:
            tenant = Tenant(name=args.tenant_name)
            db.add(tenant)
            db.commit()
            db.refresh(tenant)

        api_key = APIKey(
            tenant_id=tenant.id,
            key_prefix=key_prefix,
            key_hash=key_hash,
            description=args.description,
        )
        db.add(api_key)
        db.commit()
        db.refresh(api_key)

    print(f"tenant_id={tenant.id}")
    print(f"tenant_name={tenant.name}")
    print(f"api_key_id={api_key.id}")
    print(f"api_key={raw_key}")


if __name__ == "__main__":
    main()
