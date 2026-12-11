"""Интеграционные тесты HTTP-эндпоинтов Booking.
Авторизация — настоящие JWT-токены модуля Users (POST /auth/login)."""
from fastapi.testclient import TestClient

from app.main import app

BODY = {
    "room_id": 1,
    "start_time": "2027-02-01T10:00:00+00:00",
    "end_time": "2027-02-01T11:00:00+00:00",
    "purpose": "Study group",
}


def auth(c, email, password):
    r = c.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def student(c):
    return auth(c, "student@university.kz", "Student12345")


def teacher(c):
    return auth(c, "teacher@university.kz", "Teacher12345")


def admin(c):
    return auth(c, "admin@university.kz", "Admin12345")


def test_requires_jwt():
    with TestClient(app) as c:
        assert c.post("/bookings", json=BODY).status_code == 401


def test_full_flow():
    with TestClient(app) as c:
        hs, ht = student(c), teacher(c)
        r = c.post("/bookings", json=BODY, headers=hs)
        assert r.status_code == 201
        bid = r.json()["id"]

        assert c.post("/bookings", json=BODY, headers=ht).status_code == 409
        assert len(c.get("/bookings/me", headers=hs).json()) == 1
        assert c.get(f"/bookings/{bid}", headers=ht).status_code == 403

        r = c.patch(f"/bookings/{bid}", json={"purpose": "Exam prep"}, headers=hs)
        assert r.json()["purpose"] == "Exam prep"

        av = c.get("/rooms/1/availability", params={
            "start": BODY["start_time"], "end": BODY["end_time"]}, headers=hs).json()
        assert av["available"] is False

        assert c.post(f"/bookings/{bid}/cancel", headers=hs).json()["status"] == "CANCELLED"


def test_admin_can_cancel_any_booking():
    with TestClient(app) as c:
        bid = c.post("/bookings", json=BODY, headers=student(c)).json()["id"]
        r = c.post(f"/bookings/{bid}/cancel", headers=admin(c))
        assert r.json()["status"] == "CANCELLED"


def test_idempotent_retry_over_http():
    with TestClient(app) as c:
        h = {**student(c), "Idempotency-Key": "abc-123"}
        r1 = c.post("/bookings", json=BODY, headers=h)
        r2 = c.post("/bookings", json=BODY, headers=h)
        assert r1.json()["id"] == r2.json()["id"]
        assert r2.headers.get("Idempotent-Replayed") == "true"


def test_inactive_room_cannot_be_booked():
    """Связка модулей: админ деактивирует аудиторию (модуль 1) -> бронь запрещена (модуль 2)."""
    with TestClient(app) as c:
        assert c.put("/resources/1", json={"is_active": False}, headers=admin(c)).status_code == 200
        assert c.post("/bookings", json=BODY, headers=student(c)).status_code == 409


def test_resource_with_bookings_cannot_be_deleted():
    with TestClient(app) as c:
        c.post("/bookings", json=BODY, headers=student(c))
        assert c.delete("/resources/1", headers=admin(c)).status_code == 409
