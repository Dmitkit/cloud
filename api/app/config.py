"""Конфигурация приложения, читаемая из переменных окружения."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    db_connect_attempts: int
    db_connect_delay: float


def load_settings() -> Settings:
    return Settings(
        database_url=os.getenv(
            "DATABASE_URL", "postgresql://app:app_secret@db:5432/appdb"
        ),
        db_connect_attempts=int(os.getenv("DB_CONNECT_ATTEMPTS", "30")),
        db_connect_delay=float(os.getenv("DB_CONNECT_DELAY", "1")),
    )


settings = load_settings()
