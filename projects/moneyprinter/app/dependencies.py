from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db_session
from app.models import APIKey, Tenant
from app.services.auth_service import validate_api_key


@dataclass
class AuthenticatedTenant:
    tenant: Tenant
    api_key: APIKey


def get_db(db: Session = Depends(get_db_session)) -> Session:
    return db


def require_authenticated_tenant(
    db: Session = Depends(get_db),
    api_key: str | None = Header(default=None, alias=settings.api_key_header),
) -> AuthenticatedTenant:
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API key.",
        )

    result = validate_api_key(db, api_key)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key.",
        )

    if result.revoked:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="API key has been revoked.",
        )

    if not result.tenant.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant is inactive.",
        )

    return AuthenticatedTenant(tenant=result.tenant, api_key=result.api_key)
