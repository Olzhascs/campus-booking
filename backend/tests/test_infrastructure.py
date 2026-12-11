"""
Интеграционные тесты инфраструктуры. Запускаются против поднятой системы:

    docker compose up -d --build
    pip install pytest httpx
    pytest backend/tests/test_infrastructure.py -v

Переменная BASE_URL (по умолчанию http://localhost:8080) — адрес nginx.
Тест отказа сам останавливает и запускает backend2 через `docker compose`.
"""
import collections
import os
import pathlib
import subprocess
import time
import uuid

import httpx
import pytest

BASE_URL = os.getenv("BASE_URL", "http://localhost:8080")
PROJECT_DIR = pathlib.Path(__file__).resolve().parents[2]


def _up() -> bool:
    try:
        return httpx.get(f"{BASE_URL}/nginx-health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _up(), reason=f"система не запущена на {BASE_URL}")


def compose(*args: str) -> str:
    return subprocess.run(
        ["docker", "compose", *args], cwd=PROJECT_DIR, check=True, capture_output=True, text=True
    ).stdout


def hit(n: int) -> tuple[collections.Counter, int]:
    """Делает n запросов, возвращает распределение по экземплярам и число ошибок."""
    dist, errors = collections.Counter(), 0
    with httpx.Client(timeout=5) as client:
        for _ in range(n):
            try:
                r = client.get(f"{BASE_URL}/api/info")
                if r.status_code == 200:
                    dist[r.json()["instance"]] += 1
                else:
                    errors += 1
            except httpx.HTTPError:
                errors += 1
    return dist, errors


def test_nginx_health():
    assert httpx.get(f"{BASE_URL}/nginx-health").status_code == 200


def test_backend_health_through_lb():
    r = httpx.get(f"{BASE_URL}/health")
    assert r.status_code == 200
    body = r.json()
    assert body["checks"]["db_primary"] == "ok"
    assert body["checks"]["redis"] == "ok"


def test_load_balancing_uses_all_instances():
    dist, errors = hit(60)
    print("Распределение:", dict(dist))
    assert errors == 0
    assert set(dist) == {"backend-1", "backend-2", "backend-3"}


def test_redis_state_is_shared_between_instances():
    # Общий счётчик в Redis растёт монотонно независимо от того, какой экземпляр ответил
    totals = [httpx.get(f"{BASE_URL}/api/info").json()["request_counters"]["all_instances"] for _ in range(6)]
    assert totals == sorted(totals)
    assert len(set(totals)) == 6


def test_postgres_replication():
    marker = f"repl-{uuid.uuid4().hex[:8]}"
    compose(
        "exec", "-T", "postgres-primary", "psql", "-U", "campus", "-d", "campus_booking", "-c",
        f"CREATE TABLE IF NOT EXISTS repl_check(id serial PRIMARY KEY, marker text); "
        f"INSERT INTO repl_check(marker) VALUES ('{marker}');",
    )
    for _ in range(20):
        out = compose(
            "exec", "-T", "postgres-replica", "psql", "-U", "campus", "-d", "campus_booking", "-tAc",
            f"SELECT count(*) FROM repl_check WHERE marker = '{marker}'",
        )
        if out.strip() == "1":
            break
        time.sleep(0.5)
    assert out.strip() == "1", "запись не появилась на реплике"

    # Реплика только для чтения
    with pytest.raises(subprocess.CalledProcessError):
        compose(
            "exec", "-T", "postgres-replica", "psql", "-U", "campus", "-d", "campus_booking",
            "-v", "ON_ERROR_STOP=1", "-c", "INSERT INTO repl_check(marker) VALUES ('x')",
        )


def test_failover_when_one_backend_is_down():
    compose("stop", "backend2")
    try:
        time.sleep(2)
        dist, errors = hit(60)
        print("Без backend2:", dict(dist), "ошибок:", errors)
        assert errors == 0, "клиенты не должны видеть ошибок при падении одного экземпляра"
        assert "backend-2" not in dist
        assert set(dist) == {"backend-1", "backend-3"}
    finally:
        compose("start", "backend2")

    # После восстановления backend2 снова получает трафик
    deadline = time.time() + 60
    while time.time() < deadline:
        dist, _ = hit(30)
        if "backend-2" in dist:
            break
        time.sleep(3)
    assert "backend-2" in dist, "backend2 не вернулся в балансировку"
