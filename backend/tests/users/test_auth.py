def test_register_ok(client):
    r = client.post("/auth/register", json={
        "email": "new@university.kz", "full_name": "Новый Пользователь",
        "password": "Password123", "role": "student",
    })
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "new@university.kz"
    assert body["role"]["name"] == "student"
    assert "hashed_password" not in body


def test_register_duplicate_email(client):
    payload = {"email": "dup@university.kz", "full_name": "Дубль Дублев",
               "password": "Password123", "role": "student"}
    assert client.post("/auth/register", json=payload).status_code == 201
    assert client.post("/auth/register", json=payload).status_code == 409


def test_register_short_password_rejected(client):
    r = client.post("/auth/register", json={
        "email": "short@university.kz", "full_name": "Коротыш",
        "password": "123", "role": "student"})
    assert r.status_code == 422


def test_register_invalid_email_rejected(client):
    r = client.post("/auth/register", json={
        "email": "not-an-email", "full_name": "Кто То",
        "password": "Password123", "role": "student"})
    assert r.status_code == 422


def test_password_is_hashed(client, db):
    from sqlalchemy import select
    from app.modules.users.models import User
    client.post("/auth/register", json={
        "email": "hash@university.kz", "full_name": "Хеш Тестов",
        "password": "Password123", "role": "student"})
    user = db.scalar(select(User).where(User.email == "hash@university.kz"))
    assert user.hashed_password != "Password123"
    assert user.hashed_password.startswith("$2")


def test_login_ok(client):
    r = client.post("/auth/login", json={"email": "admin@university.kz", "password": "Admin12345"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    assert r.json()["access_token"]


def test_login_wrong_password(client):
    r = client.post("/auth/login", json={"email": "admin@university.kz", "password": "wrong"})
    assert r.status_code == 401


def test_login_unknown_user(client):
    r = client.post("/auth/login", json={"email": "ghost@university.kz", "password": "Whatever123"})
    assert r.status_code == 401
