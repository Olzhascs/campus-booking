"""Тесты одновременных запросов (race conditions) и безопасных повторов."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.modules.booking import services
from app.modules.booking.schemas import BookingCreate

T0 = datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc)
N = 20


def body(room=1):
    return BookingCreate(room_id=room, start_time=T0, end_time=T0 + timedelta(hours=1))


def count_bookings():
    with services.database.pool.connection() as c:
        return c.execute("SELECT count(*) AS n FROM bookings").fetchone()["n"]


def test_20_users_same_slot_only_one_wins():
    def attempt(uid):
        try:
            services.create_booking(uid, body(), None)
            return 201
        except HTTPException as e:
            return e.status_code

    with ThreadPoolExecutor(N) as ex:
        codes = list(ex.map(attempt, range(1, N + 1)))

    assert codes.count(201) == 1
    assert codes.count(409) == N - 1
    assert count_bookings() == 1


def test_same_idempotency_key_in_parallel_creates_one_booking():
    """Клиент ушёл по таймауту и 20 раз повторил один и тот же запрос."""
    def attempt(_):
        b, _replayed = services.create_booking(1, body(), "retry-key")
        return b["id"]

    with ThreadPoolExecutor(N) as ex:
        ids = list(ex.map(attempt, range(N)))

    assert len(set(ids)) == 1
    assert count_bookings() == 1


def test_different_rooms_do_not_block_each_other():
    def attempt(room):
        return services.create_booking(room, body(room), None)[0]["id"]

    with ThreadPoolExecutor(3) as ex:
        ids = list(ex.map(attempt, [1, 2, 3]))
    assert len(set(ids)) == 3


def test_parallel_cancel_is_safe():
    b, _ = services.create_booking(1, body(), None)
    from app.modules.booking.auth import CurrentUser
    u = CurrentUser(id=1, role="user")
    with ThreadPoolExecutor(10) as ex:
        results = list(ex.map(lambda _: services.cancel_booking(b["id"], u)["status"], range(10)))
    assert set(results) == {"CANCELLED"}
