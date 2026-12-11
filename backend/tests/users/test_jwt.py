import jwt
import pytest

from app.modules.users.config import settings
from app.modules.users.security import create_access_token, decode_access_token


def test_token_payload_contains_sub_and_role():
    token = create_access_token(subject="7", role="teacher")
    payload = decode_access_token(token)
    assert payload["sub"] == "7"
    assert payload["role"] == "teacher"
    assert "exp" in payload


def test_token_signed_with_other_key_is_rejected():
    token = jwt.encode({"sub": "1", "role": "admin"}, "other-key", algorithm="HS256")
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(token)


def test_me_requires_token(client):
    assert client.get("/users/me").status_code == 401


def test_me_rejects_garbage_token(client):
    r = client.get("/users/me", headers={"Authorization": "Bearer not.a.token"})
    assert r.status_code == 401


def test_me_rejects_expired_token(client, monkeypatch):
    monkeypatch.setattr(settings, "ACCESS_TOKEN_EXPIRE_MINUTES", -1)
    token = create_access_token(subject="1", role="admin")
    r = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert "expired" in r.json()["detail"].lower()


def test_me_returns_profile(client, admin_headers):
    r = client.get("/users/me", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["email"] == "admin@university.kz"
    assert r.json()["role"]["name"] == "admin"
