"""Интеграционные тесты HTTP-эндпоинтов."""
from fastapi.testclient import TestClient

from app.main import app

# Без `with`: lifespan не запускается, пул БД открывает conftest.py
client = TestClient(app)

H = {"X-User-Id": "1", "X-User-Role": "user"}
BODY = {
    "room_id": 1,
    "start_time": "2027-02-01T10:00:00+00:00",
    "end_time": "2027-02-01T11:00:00+00:00",
    "purpose": "Study group",
}


def test_full_flow():
    c = client
    r = c.post("/bookings", json=BODY, headers=H)
    assert r.status_code == 201
    bid = r.json()["id"]

    assert c.post("/bookings", json=BODY, headers={**H, "X-User-Id": "2"}).status_code == 409
    assert len(c.get("/bookings/me", headers=H).json()) == 1
    assert c.get(f"/bookings/{bid}", headers={**H, "X-User-Id": "2"}).status_code == 403

    r = c.patch(f"/bookings/{bid}", json={"purpose": "Exam prep"}, headers=H)
    assert r.json()["purpose"] == "Exam prep"

    av = c.get("/rooms/1/availability", params={
        "start": BODY["start_time"], "end": BODY["end_time"]}, headers=H).json()
    assert av["available"] is False

    assert c.post(f"/bookings/{bid}/cancel", headers=H).json()["status"] == "CANCELLED"


def test_idempotent_retry_over_http():
    h = {**H, "Idempotency-Key": "abc-123"}
    r1 = client.post("/bookings", json=BODY, headers=h)
    r2 = client.post("/bookings", json=BODY, headers=h)
    assert r1.json()["id"] == r2.json()["id"]
    assert r2.headers["Idempotent-Replayed"] == "true"


def test_validation_and_auth():
    bad = {**BODY, "end_time": "2027-02-01T09:00:00+00:00"}
    assert client.post("/bookings", json=bad, headers=H).status_code == 422
    assert client.post("/bookings", json=BODY).status_code == 422  # нет X-User-Id