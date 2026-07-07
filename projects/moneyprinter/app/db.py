from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.config import settings


Base = declarative_base()


def _build_engine():
    connect_args = {}
    if settings.database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    return create_engine(
        settings.database_url,
        connect_args=connect_args,
        future=True,
    )


engine = _build_engine()
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def _ensure_jobs_table_columns() -> None:
    required_columns = {
        "logs": "ALTER TABLE jobs ADD COLUMN logs JSON",
        "webhook_url": "ALTER TABLE jobs ADD COLUMN webhook_url VARCHAR(1024)",
        "webhook_status": "ALTER TABLE jobs ADD COLUMN webhook_status VARCHAR(64)",
        "min_duration_seconds": "ALTER TABLE jobs ADD COLUMN min_duration_seconds INTEGER",
        "render_provider": "ALTER TABLE jobs ADD COLUMN render_provider VARCHAR(64)",
        "tts_provider": "ALTER TABLE jobs ADD COLUMN tts_provider VARCHAR(64)",
        "attempt_count": "ALTER TABLE jobs ADD COLUMN attempt_count INTEGER",
        "last_error_at": "ALTER TABLE jobs ADD COLUMN last_error_at DATETIME",
    }

    with engine.begin() as connection:
        inspector = inspect(connection)
        if "jobs" not in inspector.get_table_names():
            return

        existing = {column["name"] for column in inspector.get_columns("jobs")}
        for column_name, ddl in required_columns.items():
            if column_name not in existing:
                connection.execute(text(ddl))

        connection.execute(
            text(
                """
                UPDATE jobs
                SET min_duration_seconds = COALESCE(min_duration_seconds, :default_min_duration),
                    render_provider = COALESCE(render_provider, 'moneyprinter'),
                    tts_provider = COALESCE(tts_provider, 'tiktok'),
                    attempt_count = COALESCE(attempt_count, 0),
                    webhook_status = COALESCE(webhook_status, 'disabled')
                """
            ),
            {"default_min_duration": settings.default_min_duration_seconds},
        )


def init_db() -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.tenants_dir.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    _ensure_jobs_table_columns()


def get_db_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
