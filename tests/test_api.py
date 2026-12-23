#!/usr/bin/env python3
"""Интеграционный smoke-тест API. Требует только стандартную библиотеку Python.

Перед запуском поднимите систему:
    docker compose up --build -d
Затем:
    python tests/test_api.py
"""

from __future__ import annotations

import http.client
import json
import os
import sys
import time
import unittest
import uuid
from datetime import datetime
from urllib import error, request

BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8080").rstrip("/")
WAIT_SECONDS = int(os.getenv("WAIT_SECONDS", "90"))

# Сразу после `docker compose up` соединение может ещё не установиться.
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


class ItemsApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        deadline = time.monotonic() + WAIT_SECONDS
        last_problem = "нет ответа"

        while time.monotonic() < deadline:
            try:
                status, body = api_request("GET", "/health")
                if status == 200:
                    return
                last_problem = f"HTTP {status}: {body}"
            except TRANSIENT_ERRORS as exc:
                last_problem = str(exc) or exc.__class__.__name__
            time.sleep(1)

        raise RuntimeError(
            f"API недоступен по адресу {BASE_URL} за {WAIT_SECONDS} с ({last_problem}). "
            "Сначала выполните: docker compose up --build -d --wait"
        )

    def test_01_health_reports_database_up(self) -> None:
        status, body = api_request("GET", "/health")
        self.assertEqual(status, 200, body)
        self.assertEqual(body, {"status": "ok", "database": "up"})

    def test_02_root_describes_service(self) -> None:
        status, body = api_request("GET", "/")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["service"], "items-api")
        self.assertEqual(body["docs"], "/docs")

    def test_03_list_items_returns_seed_data(self) -> None:
        status, items = api_request("GET", "/items?limit=100")
        self.assertEqual(status, 200, items)
        self.assertIsInstance(items, list)
        self.assertGreaterEqual(len(items), 3, "Ожидаются стартовые записи из init.sql")

        for item in items:
            self.assertIsInstance(item["id"], int)
            self.assertTrue(item["name"])
            self.assertIsInstance(item["description"], str)
            # Поле created_at должно быть корректным ISO-8601 datetime.
            datetime.fromisoformat(item["created_at"].replace("Z", "+00:00"))

        status, limited = api_request("GET", "/items?limit=1")
        self.assertEqual(status, 200, limited)
        self.assertEqual(len(limited), 1)

    def test_04_create_read_update_list_delete_item(self) -> None:
        name = f"integration-test-{uuid.uuid4().hex[:8]}"
        description = "Запись создана интеграционным тестом"

        status, created = api_request(
            "POST", "/items", {"name": name, "description": description}
        )
        self.assertEqual(status, 201, created)
        self.assertIsInstance(created["id"], int)
        self.assertEqual(created["name"], name)
        self.assertEqual(created["description"], description)

        item_id = created["id"]
        try:
            status, fetched = api_request("GET", f"/items/{item_id}")
            self.assertEqual(status, 200, fetched)
            self.assertEqual(fetched, created)

            status, items = api_request("GET", "/items?limit=100")
            self.assertEqual(status, 200, items)
            self.assertIn(item_id, [item["id"] for item in items])
        finally:
            status, body = api_request("DELETE", f"/items/{item_id}")
            self.assertEqual(status, 204, body)

        status, body = api_request("GET", f"/items/{item_id}")
        self.assertEqual(status, 404, body)

    def test_05_validation_errors(self) -> None:
        for payload in (
            {},
            {"name": ""},
            {"name": "   "},
            {"name": "x" * 121},
            {"name": "ok", "description": "x" * 1001},
            {"name": "ok", "description": None},
        ):
            with self.subTest(payload=payload):
                status, body = api_request("POST", "/items", payload)
                self.assertEqual(status, 422, body)

    def test_06_not_found_and_invalid_parameters(self) -> None:
        missing_id = 2_147_483_647
        status, body = api_request("GET", f"/items/{missing_id}")
        self.assertEqual(status, 404, body)

        status, body = api_request("DELETE", f"/items/{missing_id}")
        self.assertEqual(status, 404, body)

        for path in ("/items/0", "/items/-1", "/items?limit=0", "/items?limit=101"):
            with self.subTest(path=path):
                status, body = api_request("GET", path)
                self.assertEqual(status, 422, body)

    def test_07_unknown_route_returns_404(self) -> None:
        status, _ = api_request("GET", "/does-not-exist")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    # Чтобы русскоязычные сообщения корректно отображались в консоли Windows.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    print(f"Проверяем API: {BASE_URL}", flush=True)
    unittest.main(verbosity=2)
