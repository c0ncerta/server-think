from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
import os
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_csv(raw: str) -> list[str]:
    return [item.strip().upper() for item in raw.split(',') if item.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra='ignore', env_ignore_empty=True)

    DATABASE_URL: str = 'postgresql+psycopg://postgres:postgres@localhost:5432/apuesta'
    DATABASE_URL_POOLED: str = ''
    DATABASE_URL_DIRECT: str = ''
    DB_POOL_SIZE: int = 2
    DB_MAX_OVERFLOW: int = 0
    DB_POOL_TIMEOUT_SECONDS: float = 10.0
    DB_POOL_RECYCLE_SECONDS: int = 1800
    DB_REQUIRE_NEON_POOLED: bool = False

    FOOTBALL_DATA_BASE_URL: str = 'https://api.football-data.org/v4'
    FOOTBALL_DATA_TOKEN: str | None = None

    ODDS_API_IO_BASE_URL: str = 'https://api.odds-api.io/v3'
    ODDS_API_IO_KEY: str | None = None
    ODDS_API_IO_BOOKMAKERS: str = 'stake,betfair'
    ODDS_API_IO_MAX_EVENTS_PER_REFRESH: int = 50
    THE_ODDS_API_ENABLED: bool = True
    THE_ODDS_API_BASE_URL: str = 'https://api.the-odds-api.com/v4'
    THE_ODDS_API_KEY: str | None = None
    THE_ODDS_API_REGIONS: str = 'eu'
    THE_ODDS_API_SPORT_KEY_WC: str = 'soccer_fifa_world_cup'
    THE_ODDS_API_SPORT_KEY_PD: str = 'soccer_spain_la_liga'
    THE_ODDS_API_SPORT_KEY_CL: str = 'soccer_uefa_champs_league'
    THE_ODDS_API_SPORT_KEY_EPL: str = 'soccer_epl'
    ODDSPAPI_ENABLED: bool = True
    ODDSPAPI_BASE_URL: str = 'https://api.oddspapi.io/v4'
    ODDSPAPI_KEY: str | None = None
    ODDSPAPI_REGIONS: str = 'eu'
    ODDSPAPI_SPORT_KEY_WC: str = 'international::fifa-world-cup'
    ODDSPAPI_SPORT_KEY_PD: str = 'soccer_spain_la_liga'
    ODDSPAPI_SPORT_KEY_CL: str = 'soccer_uefa_champs_league'
    ODDSPAPI_SPORT_KEY_EPL: str = 'england::premier-league'

    SPORTMONKS_BASE_URL: str = 'https://api.sportmonks.com/v3/football'
    SPORTMONKS_API_TOKEN: str | None = None

    AUTO_REFRESH_ON_START: bool = True
    AUTO_REFRESH_SEASON: int | None = None

    DEFAULT_COMPETITIONS: str = 'WC,PD,CL,EPL'
    DEFAULT_MARKETS: str = 'OU_0_5,OU_1_5,OU_2_5,OU_3_5,OU_4_5,MATCH_RESULT,BTTS,DOUBLE_CHANCE,CORNERS_OU_9_5,CARDS_OU_4_5'
    SCHEDULER_DEFAULT_COMPETITIONS: str = 'WC'
    SCHEDULER_DEFAULT_MARKETS: str = ''

    XG_FALLBACK_MODE: Literal['INSUFFICIENT', 'LEAGUE_AVG'] = 'INSUFFICIENT'
    MODEL_METHOD: Literal['SMA', 'EMA'] = 'EMA'
    MODEL_WINDOW: int = 8
    LEAGUE_AVG_TOTAL_XG: float = 2.6
    HOME_ADV: float = 1.05
    REMOVE_VIG_DEFAULT: bool = True

    KELLY_FRACTION: float = 0.25
    KELLY_CAP: float = 0.02

    REQUEST_TIMEOUT_SECONDS: float = 20.0
    PROVIDER_HTTP_MAX_RETRIES: int = 2
    PROVIDER_HTTP_RETRY_BACKOFF_SECONDS: float = 0.5
    PROVIDER_CIRCUIT_BREAKER_THRESHOLD: int = 5
    PROVIDER_CIRCUIT_BREAKER_COOLDOWN: float = 120.0

    # Security & operational
    ADMIN_AUTH_TOKEN_SECRET: str = ''
    ADMIN_BOOTSTRAP_EMAILS: str = ''
    ADMIN_LOGIN_CODE_TTL_MINUTES: int = 15
    ADMIN_LOGIN_CODE_RESEND_SECONDS: int = 60
    ADMIN_LOGIN_CODE_MAX_VERIFY_ATTEMPTS: int = 5
    REDIS_URL: str = ''
    REDIS_SOCKET_TIMEOUT_SECONDS: float = 1.5
    REFRESH_JOB_BACKEND: Literal['auto', 'memory', 'redis'] = 'auto'
    REFRESH_JOB_QUEUE_KEY: str = 'apuesta:refresh-jobs:queue'
    REFRESH_JOB_DISPATCH_LOCK_KEY: str = 'apuesta:refresh-jobs:dispatch-lock'
    REFRESH_JOB_RUN_LOCK_KEY: str = 'apuesta:refresh-jobs:run-lock'
    REFRESH_JOB_LOCK_TTL_SECONDS: int = 900
    REFRESH_JOB_HEARTBEAT_SECONDS: int = 10
    REFRESH_JOB_EVENT_PREFIX: str = 'apuesta:refresh-jobs:events'
    REFRESH_JOB_RECOVERY_GRACE_SECONDS: int = 30
    SCHEDULER_CONTROL_PREFIX: str = 'apuesta:scheduler'
    SCHEDULER_CONTROL_POLL_SECONDS: float = 1.0
    ADMIN_SYNC_REFRESH_ENABLED: bool = True
    AUTH_REQUEST_CODE_RATE_LIMIT_WINDOW_SECONDS: int = 300
    AUTH_REQUEST_CODE_RATE_LIMIT_MAX_ATTEMPTS: int = 5
    AUTH_REQUEST_CODE_LOCKOUT_SECONDS: int = 600
    AUTH_VERIFY_CODE_RATE_LIMIT_WINDOW_SECONDS: int = 300
    AUTH_VERIFY_CODE_RATE_LIMIT_MAX_ATTEMPTS: int = 10
    AUTH_VERIFY_CODE_LOCKOUT_SECONDS: int = 900
    AUTH_EMAIL_FROM: str = ''
    AUTH_SMTP_HOST: str = ''
    AUTH_SMTP_PORT: int = 587
    AUTH_SMTP_USERNAME: str = ''
    AUTH_SMTP_PASSWORD: str = ''
    AUTH_SMTP_USE_TLS: bool = True
    INTERNAL_SERVICE_TOKEN: str = ''
    SECURITY_EVENT_RETENTION_DAYS: int = 14
    SECURITY_EVENT_SITE_KEY: str = 'apuesta'
    API_DOCS_ENABLED: bool = True
    CORS_ORIGINS: list[str] = ['http://localhost:3000', 'http://127.0.0.1:3000']
    ALLOWED_HOSTS: list[str] = ['localhost', '127.0.0.1', 'api', 'apuesta-api']
    PROVIDER_RATE_LIMIT_SECONDS: float = 1.0
    UNDERSTAT_ENABLED: bool = True
    MANUAL_ODDS_ENABLED: bool = False
    SPORTMONKS_ENABLED: bool = True
    SPORTMONKS_XG_ENABLED: bool = True
    SPORTMONKS_XG_OVERWRITE: bool = False
    SPORTMONKS_XG_COMPETITIONS: str = 'WC,PD,CL,EPL'
    SPORTMONKS_INCREMENTAL_LOOKBACK_DAYS: int = 21
    SPORTMONKS_LEAGUE_FILTER_KEY: str = 'fixtureLeagues'
    SPORTMONKS_LEAGUE_ID_WC: int | None = None
    SPORTMONKS_LEAGUE_ID_PD: int | None = None
    SPORTMONKS_LEAGUE_ID_CL: int | None = None
    SPORTMONKS_LEAGUE_ID_EPL: int | None = None
    INGEST_DIAGNOSTICS_RETENTION_DAYS: int = 30
    EVALUATION_REPORTS_RETENTION_DAYS: int = 90
    ODDS_SNAPSHOTS_COMPACTION_RETENTION_DAYS: int = 21
    ODDS_SNAPSHOTS_COMPACTION_KEEP_PER_KEY: int = 2
    SCHEDULER_ENABLED: bool = True
    SCHEDULER_INTERVAL_MINUTES: int = 360
    SCHEDULER_ODDS_INTERVAL_MINUTES: int = 30
    SMART_ODDS_POLLING_ENABLED: bool = True
    SMART_ODDS_POLLING_NON_BLOCKING_COMPETITIONS: str = 'CL'
    SMART_ODDS_POLLING_IDLE_HORIZON_HOURS: int = 48
    SMART_ODDS_POLLING_WARM_WINDOW_HOURS: int = 24
    SMART_ODDS_POLLING_HOT_WINDOW_HOURS: int = 8
    SMART_ODDS_POLLING_FRESH_IDLE_MINUTES: int = 360
    SMART_ODDS_POLLING_FRESH_WARM_MINUTES: int = 120
    SMART_ODDS_POLLING_FRESH_HOT_MINUTES: int = 30
    SMART_ODDS_POLLING_FRESH_NON_BLOCKING_MINUTES: int = 240
    SMART_ODDS_POLLING_IDLE_INTERVAL_MINUTES: int = 180
    SMART_ODDS_POLLING_WARM_INTERVAL_MINUTES: int = 60
    SMART_ODDS_POLLING_HOT_INTERVAL_MINUTES: int = 20
    SMART_ODDS_POLLING_WARM_EVENT_BUDGET: int = 16
    SMART_ODDS_POLLING_HOT_EVENT_BUDGET: int = 32
    SMART_ODDS_POLLING_BACKOFF_BASE_MINUTES: int = 60
    SMART_ODDS_POLLING_BACKOFF_MAX_MULTIPLIER: int = 8
    SMART_ODDS_POLLING_BACKOFF_SUCCESS_RECOVERY_RUNS: int = 2
    SMART_ODDS_POLLING_SPARSE_COOLDOWN_MINUTES: int = 90
    EXPERIMENTAL_MARKETS_ENABLED: bool = True
    EXPERIMENTAL_MARKETS: str = 'CORNERS_OU_9_5,CARDS_OU_4_5'

    # --- Phase 1: Model registry ---
    MODEL_NAME: Literal['poisson', 'dixon_coles'] = 'poisson'
    MIN_SAMPLE_SIZE: int = 4
    SHRINKAGE_THRESHOLD: int = 6
    SHRINKAGE_STRENGTH: float = 0.5
    DIXON_COLES_LOW_SCORING_BIAS: float = 0.03

    # --- Phase 1: Composite filter ---
    FILTER_MIN_BLENDED_EDGE: float = 0.02
    FILTER_MIN_DATA_QUALITY: float = 0.15
    FILTER_MIN_MAPPING_CONFIDENCE: float = 0.10
    FILTER_MIN_SOURCE_COMPLETENESS: float = 0.15
    FILTER_REJECT_STALE_SINGLE_BOOK: bool = False
    FILTER_STALE_HOURS: float = 12.0
    FILTER_MAX_MODEL_MARKET_DIVERGENCE: float = 0.15

    # --- Phase 4: Evaluation / confidence thresholds ---
    CONFIDENCE_HIGH_EDGE: float = 0.035
    CONFIDENCE_HIGH_PROB: float = 0.60
    CONFIDENCE_MEDIUM_EDGE: float = 0.05
    CONFIDENCE_MEDIUM_PROB: float = 0.50
    EVAL_PENALTY_TIER_LOW_MAX: float = 0.05
    EVAL_PENALTY_TIER_MEDIUM_MAX: float = 0.15

    # --- Phase 1: Risk & staking ---
    RISK_CAP_PER_MATCH: float = 0.05
    RISK_CAP_PER_MARKET: float = 0.10
    RISK_CAP_PER_COMPETITION: float = 0.20
    RISK_MAX_TOTAL_EXPOSURE: float = 0.30

    @property
    def default_competitions_list(self) -> list[str]:
        return _parse_csv(self.DEFAULT_COMPETITIONS)

    @property
    def default_markets_list(self) -> list[str]:
        return _parse_csv(self.DEFAULT_MARKETS)

    @property
    def scheduler_competitions_list(self) -> list[str]:
        parsed = _parse_csv(self.SCHEDULER_DEFAULT_COMPETITIONS)
        return parsed or self.default_competitions_list

    @property
    def scheduler_markets_list(self) -> list[str]:
        parsed = _parse_csv(self.SCHEDULER_DEFAULT_MARKETS)
        return parsed or self.default_markets_list

    def refresh_season(self, *, competitions: list[str] | None = None, now_utc: datetime | None = None) -> int:
        if self.AUTO_REFRESH_SEASON is not None:
            return int(self.AUTO_REFRESH_SEASON)
        now = now_utc or datetime.now(timezone.utc)
        scope = competitions if competitions is not None else self.scheduler_competitions_list
        normalized_scope = {str(code).strip().upper() for code in scope if str(code).strip()}
        if 'WC' in normalized_scope:
            return now.year
        return now.year if now.month >= 7 else now.year - 1


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def get_runtime_role() -> str:
    return os.getenv('APP_RUNTIME_ROLE', 'api').strip().lower() or 'api'
