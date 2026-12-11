"""Unit-тесты бизнес-логики (валидация, хэш, сервисы)."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.modules.booking import services
from app.modules.booking.auth import CurrentUser
from app.modules.booking.schemas import BookingCreate, BookingUpdate

T0 = datetime(2027, 1, 10, 10, 0, tzinfo=timezone.utc)
H = timedelta(hours=1)
USER = CurrentUser(id=1, role="user")
OTHER = CurrentUser(id=2, role="user")
ADMIN = CurrentUser(id=99, role="admin")


def make(room=1, start=T0, end=T0 + H):
    return BookingCreate(room_id=room, start_time=start, end_time=end)


def test_end_before_start_rejected():
    with pytest.raises(ValidationError):
        make(start=T0, end=T0 - H)


def test_naive_datetime_rejected():
    with pytest.raises(ValidationError):
        BookingCreate(room_id=1, start_time="2027-01-10T10:00:00", end_time="2027-01-10T11:00:00")


def test_hash_same_body_same_hash_and_different_body_differs():
    assert services.request_hash(make()) == services.request_hash(make())
    assert services.request_hash(make()) != services.request_hash(make(room=2))


def test_create_and_overlap_conflict():
    services.create_booking(1, make(), None)
    with pytest.raises(HTTPException) as e:
        services.create_booking(2, make(start=T0 + H / 2, end=T0 + 2 * H), None)
    assert e.value.status_code == 409


def test_adjacent_bookings_allowed():
    services.create_booking(1, make(), None)
    b, _ = services.create_booking(2, make(start=T0 + H, end=T0 + 2 * H), None)
    assert b["id"]


def test_unknown_room_404():
    with pytest.raises(HTTPException) as e:
        services.create_booking(1, make(room=9999), None)
    assert e.value.status_code == 404


def test_cancel_frees_slot_and_is_repeatable():
    b, _ = services.create_booking(1, make(), None)
    services.cancel_booking(b["id"], USER)
    services.cancel_booking(b["id"], USER)  # второй раз — без ошибки
    services.create_booking(2, make(), None)  # слот снова свободен


def test_only_owner_or_admin_can_cancel():
    b, _ = services.create_booking(1, make(), None)
    with pytest.raises(HTTPException) as e:
        services.cancel_booking(b["id"], OTHER)
    assert e.value.status_code == 403
    assert services.cancel_booking(b["id"], ADMIN)["status"] == "CANCELLED"


def test_update_into_conflict_rejected():
    services.create_booking(1, make(), None)
    b2, _ = services.create_booking(2, make(start=T0 + 2 * H, end=T0 + 3 * H), None)
    with pytest.raises(HTTPException) as e:
        services.update_booking(b2["id"], OTHER, BookingUpdate(start_time=T0))
    assert e.value.status_code == 409


def test_availability():
    services.create_booking(1, make(), None)
    assert services.check_availability(1, T0, T0 + H)["available"] is False
    assert services.check_availability(1, T0 + H, T0 + 2 * H)["available"] is True


def test_idempotency_replay_and_body_mismatch():
    b1, r1 = services.create_booking(1, make(), "key-1")
    b2, r2 = services.create_booking(1, make(), "key-1")
    assert (r1, r2) == (False, True) and b1["id"] == b2["id"]
    with pytest.raises(HTTPException) as e:
        services.create_booking(1, make(room=2), "key-1")
    assert e.value.status_code == 422


def test_audit_log_written():
    b, _ = services.create_booking(1, make(), None)
    services.cancel_booking(b["id"], USER)
    with services.database.pool.connection() as c:
        actions = [r["action"] for r in c.execute("SELECT action FROM audit_logs ORDER BY id")]
    assert actions == ["CREATE", "CANCEL"]
