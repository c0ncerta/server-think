from __future__ import annotations

import logging
from hmac import compare_digest
from functools import lru_cache

import jwt
from fastapi import Header, HTTPException, Request
from jwt import InvalidTokenError

from app.core.rate_limiter import RateLimiter
from app.core.security_audit import log_security_event
from app.core.settings import get_settings
from app.providers.football_data_provider import FootballDataProvider
from app.providers.odds_api_io_provider import OddsApiIOProvider
from app.providers.oddspapi_provider import OddsPapiProvider
from app.providers.sportmonks_provider import SportmonksProvider
from app.providers.the_odds_api_provider import TheOddsApiProvider
from app.providers.understat_provider import UnderstatProvider
from app.services.ingest_service import IngestService

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_ingest_service() -> IngestService:
    """Singleton IngestService with rate-limited providers."""
    settings = get_settings()
    football_limiter = RateLimiter(min_interval_seconds=settings.PROVIDER_RATE_LIMIT_SECONDS)
    odds_limiter = RateLimiter(min_interval_seconds=settings.PROVIDER_RATE_LIMIT_SECONDS)
    fallback_odds_limiter = RateLimiter(min_interval_seconds=settings.PROVIDER_RATE_LIMIT_SECONDS)
    sportmonks_limiter = RateLimiter(min_interval_seconds=settings.PROVIDER_RATE_LIMIT_SECONDS)
    understat_provider = (
        UnderstatProvider(
            max_retries=settings.PROVIDER_HTTP_MAX_RETRIES,
            retry_backoff_seconds=settings.PROVIDER_HTTP_RETRY_BACKOFF_SECONDS,
        )
        if settings.UNDERSTAT_ENABLED
        else None
    )
    sportmonks_provider = (
        SportmonksProvider(settings, rate_limiter=sportmonks_limiter)
        if settings.SPORTMONKS_ENABLED and settings.SPORTMONKS_XG_ENABLED
        else None
    )
    the_odds_api_provider = (
        TheOddsApiProvider(settings, rate_limiter=fallback_odds_limiter)
        if settings.THE_ODDS_API_ENABLED and bool(settings.THE_ODDS_API_KEY)
        else None
    )
    oddspapi_limiter = RateLimiter(min_interval_seconds=settings.PROVIDER_RATE_LIMIT_SECONDS)
    oddspapi_provider = (
        OddsPapiProvider(settings, rate_limiter=oddspapi_limiter)
        if settings.ODDSPAPI_ENABLED and bool(settings.ODDSPAPI_KEY)
        else None
    )
    secondary_providers: list[tuple[str, object]] = []
    if the_odds_api_provider is not None:
        secondary_providers.append(('the-odds-api.com', the_odds_api_provider))
    if oddspapi_provider is not None:
        secondary_providers.append(('oddspapi.com', oddspapi_provider))
    return IngestService(
        FootballDataProvider(settings, rate_limiter=football_limiter),
        OddsApiIOProvider(settings, rate_limiter=odds_limiter),
        odds_fallback_provider=the_odds_api_provider,
        odds_secondary_providers=secondary_providers,
        understat_provider=understat_provider,
        sportmonks_provider=sportmonks_provider,
        settings=settings,
    )


def get_football_provider() -> FootballDataProvider:
    settings = get_settings()
    limiter = RateLimiter(min_interval_seconds=settings.PROVIDER_RATE_LIMIT_SECONDS)
    return FootballDataProvider(settings, rate_limiter=limiter)


def _extract_bearer_token(authorization: str | object) -> str:
    prefix = 'Bearer '
    if isinstance(authorization, str) and authorization.startswith(prefix):
        return authorization[len(prefix):].strip()
    return ''


def verify_admin(
    request: Request = None,  # type: ignore[assignment]
    authorization: str = Header(default=''),
) -> None:
    """Dependency that validates admin access via signed admin token."""
    settings = get_settings()
    token = _extract_bearer_token(authorization)
    if token and settings.ADMIN_AUTH_TOKEN_SECRET:
        try:
            payload = jwt.decode(
                token,
                settings.ADMIN_AUTH_TOKEN_SECRET,
                algorithms=['HS256'],
                issuer='apuesta-web',
                options={'require': ['exp', 'iat', 'iss', 'sub']},
            )
        except InvalidTokenError as exc:
            log_security_event(
                event='admin_api.access',
                outcome='denied',
                request=request,
                reason='invalid_token',
            )
            raise HTTPException(status_code=401, detail='Invalid admin access token.') from exc

        if payload.get('type') != 'admin_access' or payload.get('role') != 'admin':
            log_security_event(
                event='admin_api.access',
                outcome='denied',
                request=request,
                email=payload.get('email'),
                reason='invalid_claims',
            )
            raise HTTPException(status_code=401, detail='Invalid admin access token.')
        return

    log_security_event(
        event='admin_api.access',
        outcome='denied',
        request=request,
        reason='missing_token',
    )
    raise HTTPException(status_code=401, detail='Admin authentication required.')


def verify_internal_service(
    x_internal_service_token: str = Header(default=''),
) -> None:
    settings = get_settings()
    configured = settings.INTERNAL_SERVICE_TOKEN.strip()
    if configured and compare_digest(x_internal_service_token.strip(), configured):
        return
    logger.warning('internal_service_access_denied')
    raise HTTPException(status_code=401, detail='Internal service authentication required.')
