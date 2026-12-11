"""
Общий Redis для всех экземпляров backend.

Готовые помощники для модулей команды:

    distributed_lock(name)      — блокировка, общая для всех экземпляров backend.
                                  Например, Booking Module может взять блокировку
                                  на аудиторию перед проверкой доступности:

        with distributed_lock(f"resource:{resource_id}"):
            ... проверить пересечения и вставить бронирование ...

    cache_get / cache_set / cache_delete — кэш (например, список аудиторий).

Важно: блокировка в Redis — дополнительная защита и снижение нагрузки.
Окончательную гарантию от двойного бронирования должна давать БД
(транзакция + ограничение/SELECT ... FOR UPDATE), см. docs/participant3_infrastructure/CAP_PACELC.md.
"""
import json
from contextlib import contextmanager
from typing import Any

import redis

from app.core.config import settings

redis_client = redis.Redis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_connect_timeout=2,
    socket_timeout=2,
    health_check_interval=30,
)


class LockNotAcquired(Exception):
    pass


@contextmanager
def distributed_lock(name: str, timeout: int = 10, wait: float = 5.0):
    """timeout — через сколько секунд блокировка снимется сама (если процесс упал),
    wait — сколько ждать освобождения блокировки."""
    lock = redis_client.lock(f"lock:{name}", timeout=timeout, blocking_timeout=wait)
    if not lock.acquire():
        raise LockNotAcquired(name)
    try:
        yield
    finally:
        try:
            lock.release()
        except redis.exceptions.LockError:
            pass  # истёк timeout — блокировка уже снята


def cache_get(key: str) -> Any | None:
    try:
        raw = redis_client.get(f"cache:{key}")
    except redis.exceptions.RedisError:
        return None  # Redis недоступен — работаем без кэша
    return json.loads(raw) if raw else None


def cache_set(key: str, value: Any, ttl: int = 60) -> None:
    try:
        redis_client.set(f"cache:{key}", json.dumps(value, default=str), ex=ttl)
    except redis.exceptions.RedisError:
        pass


def cache_delete(key: str) -> None:
    try:
        redis_client.delete(f"cache:{key}")
    except redis.exceptions.RedisError:
        pass
