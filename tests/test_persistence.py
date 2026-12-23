#!/usr/bin/env python3
"""Проверка сохранности данных при перезапуске и пересоздании контейнеров.

Сценарий:
  1. Создаёт уникальную запись через POST /items.
  2. Выполняет `docker compose restart` и проверяет запись через GET /items/{id}.
  3. Выполняет `docker compose down` (без -v!) и `docker compose up -d`,
     затем снова проверяет запись.
  4. Удаляет тестовую запись, чтобы не засорять базу.

Требует только стандартную библиотеку Python и доступный Docker CLI.
Запускать из любой директории:
    python tests/test_persistence.py
"""

from __future__ import annotations

import http.client
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from urllib import error, request

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8080").rstrip("/")
WAIT_SECONDS = int(os.getenv("WAIT_SECONDS", "90"))

# Во время перезапуска контейнера соединение может оборваться на разных уровнях.
TRANSIENT_ERRORS = (
    error.URLError,
    http.client.HTTPException,
    ConnectionError,
    TimeoutError,
)


def api_request(method: str, path: str, payload: dict | None = None):
    """Выполняет HTTP-запрос и возвращает (статус, разобранный JSON или None)."""
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"

    req = request.Request(
        f"{BASE_URL}{path}", data=data, headers=headers, method=method
    )
    try:
        with request.urlopen(req, timeout=10) as response:
            raw = response.read().decode("utf-8")
            return response.status, json.loads(raw) if raw else None
    except error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            body = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            body = raw
        return exc.code, body


def wait_until_ready(timeout: float = WAIT_SECONDS) -> None:
    """Ждёт, пока API и БД снова начнут отвечать на /health."""
    deadline = time.monotonic() + timeout
    last_problem = "нет ответа"

    while time.monotonic() < deadline:
        try:
            status, body = api_request("GET", "/health")
            if status == 200 and isinstance(body, dict) and body.get("status") == "ok":
                return
            last_problem = f"HTTP {status}: {body}"
        except TRANSIENT_ERRORS as exc:
            last_problem = str(exc) or exc.__class__.__name__
        time.sleep(1)

    raise RuntimeError(
        f"Система не стала доступна по адресу {BASE_URL} за {timeout} с: {last_problem}"
    )


def compose(*args: str) -> None:
    """Запускает docker compose из корня репозитория."""
    command = ["docker", "compose", *args]
    print(f"\n$ {' '.join(command)}", flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def assert_item_exists(item_id: int, expected_name: str, stage: str) -> None:
    status, body = api_request("GET", f"/items/{item_id}")
    if status != 200 or not isinstance(body, dict) or body.get("name") != expected_name:
        raise RuntimeError(
            f"Запись id={item_id} не найдена {stage}: HTTP {status}, ответ: {body}"
        )
    print(f"OK: запись id={item_id} на месте {stage}", flush=True)


def main() -> int:
    print(f"API: {BASE_URL}")
    print("Ожидаем готовности системы...")
    wait_until_ready()

    name = f"persistence-check-{uuid.uuid4().hex[:8]}"
    description = "Эта запись должна пережить перезапуск и пересоздание контейнеров"

    status, created = api_request(
        "POST", "/items", {"name": name, "description": description}
    )
    if status != 201 or not isinstance(created, dict):
        raise RuntimeError(f"POST /items вернул HTTP {status}: {created}")

    item_id = created["id"]
    print(f"Создана тестовая запись: id={item_id}, name={name}")

    try:
        assert_item_exists(item_id, name, "сразу после создания")

        print("\nШаг 1/2: перезапуск контейнеров (docker compose restart)")
        compose("restart")
        wait_until_ready()
        assert_item_exists(item_id, name, "после docker compose restart")

        print(
            "\nШаг 2/2: удаление и пересоздание контейнеров "
            "(docker compose down без -v, затем up -d)"
        )
        compose("down")
        compose("up", "-d")
        wait_until_ready()
        assert_item_exists(
            item_id, name, "после docker compose down && docker compose up -d"
        )
    finally:
        # Убираем тестовую запись, только если API снова доступен.
        try:
            status, body = api_request("DELETE", f"/items/{item_id}")
            if status == 204:
                print(f"Тестовая запись id={item_id} удалена", flush=True)
            else:
                print(
                    f"Не удалось удалить тестовую запись id={item_id}: "
                    f"HTTP {status}, ответ: {body}",
                    file=sys.stderr,
                )
        except Exception as exc:  # noqa: BLE001 - очистка не должна скрывать итог теста
            print(
                f"Не удалось удалить тестовую запись id={item_id}: {exc}",
                file=sys.stderr,
            )

    print("\nPASS: данные сохраняются при перезапуске и пересоздании контейнеров.")
    return 0


if __name__ == "__main__":
    # Чтобы русскоязычные сообщения корректно отображались в консоли Windows.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:
        print(f"\nFAIL: команда docker compose завершилась с кодом {exc.returncode}", file=sys.stderr)
        raise SystemExit(exc.returncode) from exc
    except RuntimeError as exc:
        print(f"\nFAIL: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
