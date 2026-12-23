"""Подключение к PostgreSQL и ожидание его готовности при старте."""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from .config import settings


def wait_for_database() -> None:
    """Повторяет попытки подключения, пока БД не станет доступна."""
    last_error: Exception | None = None

    for attempt in range(1, settings.db_connect_attempts + 1):
        try:
            with psycopg.connect(settings.database_url, connect_timeout=3) as connection:
                connection.execute("SELECT 1")
            return
        except psycopg.OperationalError as exc:
            last_error = exc
            if attempt < settings.db_connect_attempts:
                time.sleep(settings.db_connect_delay)

    raise RuntimeError("Не удалось подключиться к базе данных") from last_error


@contextmanager
def get_connection() -> Iterator[psycopg.Connection]:
    """Открывает соединение на один запрос; при успехе транзакция коммитится."""
    with psycopg.connect(settings.database_url, row_factory=dict_row) as connection:
        yield connection
