from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import APIKey, Tenant, utcnow
from app.security import get_key_prefix, hash_api_key, secure_compare


@dataclass
class AuthValidationResult:
    tenant: Tenant
    api_key: APIKey
    revoked: bool = False


def validate_api_key(db: Session, raw_key: str) -> AuthValidationResult | None:
    key_prefix = get_key_prefix(raw_key)
    hashed_key = hash_api_key(raw_key)

    stmt = (
        select(APIKey)
        .options(joinedload(APIKey.tenant))
        .where(APIKey.key_prefix == key_prefix)
    )
    candidates = db.scalars(stmt).all()

    for candidate in candidates:
        if secure_compare(candidate.key_hash, hashed_key):
            candidate.last_used_at = utcnow()
            db.commit()
            db.refresh(candidate)
            return AuthValidationResult(
                tenant=candidate.tenant,
                api_key=candidate,
                revoked=candidate.revoked_at is not None,
            )

    return None
