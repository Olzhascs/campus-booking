"""
Точка входа backend. Здесь собираются модули всех участников:

    app/modules/users/router.py    — Участник №1 (Users & Resource Management)
    app/modules/booking/router.py  — Участник №2 (Booking Management)

Каждый модуль должен экспортировать переменную `router` (fastapi.APIRouter).
Если модуля ещё нет, backend всё равно запускается — это позволяет
поднимать инфраструктуру до того, как готов код остальных участников.
"""
import importlib
import logging
import os
import socket
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import settings
from app.core.db import read_engine, write_engine
from app.core.redis_client import redis_client

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("campus")

@asynccontextmanager
async def lifespan(_: FastAPI):
    # Модуль Booking работает через собственный пул psycopg — открываем его при старте
    if "booking" in loaded_modules:
        from app.modules.booking.database import close_pool, open_pool

        opened = open_pool(wait=False)
        yield
        if opened:
            close_pool()
    else:
        yield


app = FastAPI(
    title="Campus Booking & Resource Allocation",
    description=(
        "Единая система бронирования аудиторий.\n\n"
        "- **Участник №1** — пользователи, роли, JWT, каталог аудиторий (`/auth`, `/users`, `/resources`)\n"
        "- **Участник №2** — бронирование (`/bookings`, `/rooms/{id}/availability`)\n"
        "- **Участник №3** — распределённая инфраструктура (`/health`, `/api/info`, `/api/infra/*`)\n\n"
        "Авторизация: `POST /auth/login` → кнопка **Authorize** (username = email)."
    ),
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"]
)

# ------------------------------------------------------------------ модули команды
MODULES = {
    "users": "app.modules.users.router",      # Участник №1
    "booking": "app.modules.booking.router",  # Участник №2
}
loaded_modules: list[str] = []

for name, path in MODULES.items():
    try:
        module = importlib.import_module(path)
        app.include_router(module.router)
        loaded_modules.append(name)
        log.info("Модуль %s подключён", name)
    except ModuleNotFoundError as e:
        if e.name == path:
            log.warning("Модуль %s ещё не добавлен (%s) — пропускаю", name, path)
        else:
            raise  # ошибка внутри модуля — пусть будет видна сразу


# ------------------------------------------------------------------ middleware
@app.middleware("http")
async def add_instance_header(request: Request, call_next):
    start = time.perf_counter()
    response: Response = await call_next(request)
    response.headers["X-Instance-ID"] = settings.instance_id
    response.headers["X-Process-Time-ms"] = f"{(time.perf_counter() - start) * 1000:.1f}"
    return response


# ------------------------------------------------------------------ служебные endpoints
def _check_db(engine) -> str:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return "ok"
    except Exception as e:  # noqa: BLE001
        return f"error: {type(e).__name__}"


def _check_redis() -> str:
    try:
        redis_client.ping()
        return "ok"
    except Exception as e:  # noqa: BLE001
        return f"error: {type(e).__name__}"


@app.get("/health", tags=["infra"])
def health():
    """Проверка здоровья экземпляра. Используется Docker healthcheck.
    Экземпляр считается здоровым, если доступна primary БД.
    Redis и реплика — некритичные зависимости (деградация, а не отказ)."""
    checks = {
        "db_primary": _check_db(write_engine),
        "db_replica": _check_db(read_engine) if read_engine is not write_engine else "not configured",
        "redis": _check_redis(),
    }
    healthy = checks["db_primary"] == "ok"
    return JSONResponse(
        status_code=200 if healthy else 503,
        content={"status": "ok" if healthy else "degraded", "instance": settings.instance_id, "checks": checks},
    )


@app.get("/api/info", tags=["infra"])
def info():
    """Показывает, какой экземпляр обработал запрос — для демонстрации балансировки."""
    counters = {}
    try:
        counters["this_instance"] = redis_client.incr(f"requests:{settings.instance_id}")
        counters["all_instances"] = redis_client.incr("requests:total")
    except Exception:  # noqa: BLE001
        counters = {"error": "redis unavailable"}
    return {
        "instance": settings.instance_id,
        "hostname": socket.gethostname(),
        "pid": os.getpid(),
        "modules": loaded_modules,
        "request_counters": counters,
    }


@app.get("/api/infra/replication", tags=["infra"])
def replication_status():
    """Состояние репликации PostgreSQL: роли узлов и отставание реплики."""
    result: dict = {}
    try:
        with write_engine.connect() as conn:
            result["primary"] = {
                "in_recovery": conn.execute(text("SELECT pg_is_in_recovery()")).scalar(),
                "replicas": [
                    dict(r._mapping)
                    for r in conn.execute(text(
                        "SELECT application_name, host(client_addr) AS client_addr, state, sync_state, "
                        "pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn) AS lag_bytes "
                        "FROM pg_stat_replication"
                    ))
                ],
            }
    except Exception as e:  # noqa: BLE001
        result["primary"] = {"error": type(e).__name__}

    if read_engine is not write_engine:
        try:
            with read_engine.connect() as conn:
                row = conn.execute(text(
                    "SELECT pg_is_in_recovery() AS in_recovery, "
                    "CASE WHEN pg_last_wal_receive_lsn() = pg_last_wal_replay_lsn() THEN 0 "
                    "ELSE EXTRACT(EPOCH FROM (now() - pg_last_xact_replay_timestamp())) END AS lag_seconds"
                )).mappings().one()
                result["replica"] = dict(row)
        except Exception as e:  # noqa: BLE001
            result["replica"] = {"error": type(e).__name__}
    return result


@app.get("/", include_in_schema=False)
def root():
    return {"service": "Campus Booking API", "instance": settings.instance_id, "docs": "/docs"}
