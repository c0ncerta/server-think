from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    app_name: str = "MoneyPrinter SaaS"
    api_v1_prefix: str = "/api/v1"
    api_key_header: str = "X-API-Key"
    host: str = "0.0.0.0"
    port: int = 8080
    public_base_url: str = "http://localhost:8080"

    base_dir: Path = ROOT_DIR
    data_dir: Path = ROOT_DIR / "data"
    sqlite_path: Path = ROOT_DIR / "data" / "app.db"
    tenants_dir: Path = ROOT_DIR / "data" / "tenants"

    redis_url: str = "redis://localhost:6379/0"
    rq_queue_name: str = "video_generation"
    rq_job_timeout: int = 14_400

    upstream_backend_path: Path = ROOT_DIR / "Backend"
    songs_dir: str | None = None
    env_file_path: Path = ROOT_DIR / ".env"

    default_min_duration_seconds: int = 15
    max_render_attempts: int = 2
    runner_timeout_seconds: int = 14_400

    webhook_timeout_seconds: int = 10
    webhook_max_retries: int = 2
    webhook_host_allowlist: str = ""
    outbound_webhook_secret: str = ""

    cleanup_interval_seconds: int = 3_600
    job_retention_hours: int = 24

    keep_failed_artifacts: bool = True
    keep_success_artifacts: bool = False
    default_channel: str = "smoker-shorts"

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.sqlite_path}"

    @property
    def effective_songs_dir(self) -> Path:
        if self.songs_dir and self.songs_dir.strip():
            return Path(self.songs_dir).expanduser().resolve()
        return (self.upstream_backend_path.parent / "Songs").resolve()

    @property
    def allowed_webhook_hosts(self) -> set[str]:
        raw_hosts = [item.strip().lower() for item in self.webhook_host_allowlist.split(",")]
        return {host for host in raw_hosts if host}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
