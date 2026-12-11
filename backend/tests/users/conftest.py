"""Тесты модуля Users (Участник №1): SQLite в памяти, без внешних сервисов."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import Base, get_db, get_read_db
from app.modules.users.security import hash_password
from app.main import app
from app.modules.users.models import Resource, ResourceType, Role, User

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()




@pytest.fixture()
def db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSession()
    for name in ("student", "teacher", "admin"):
        session.add(Role(name=name, description=name))
    session.commit()

    rt = ResourceType(name="lecture_hall", description="Лекционная")
    session.add(rt)
    session.add(ResourceType(name="lab", description="Лаборатория"))
    session.commit()

    admin_role = session.scalar(select(Role).where(Role.name == "admin"))
    session.add(User(
        email="admin@university.kz", full_name="Admin",
        hashed_password=hash_password("Admin12345"), role_id=admin_role.id,
    ))
    session.add(Resource(
        code="A101", name="Лекционная 101", building="A", floor=1,
        capacity=120, type_id=rt.id,
    ))
    session.commit()
    yield session
    session.close()


@pytest.fixture()
def client(db):
    # подменяем БД только на время тестов этого модуля
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_read_db] = override_get_db  # чтение с "реплики" — та же SQLite
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


def _token(client, email, password):
    r = client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture()
def admin_headers(client):
    return {"Authorization": f"Bearer {_token(client, 'admin@university.kz', 'Admin12345')}"}


@pytest.fixture()
def student_headers(client):
    client.post("/auth/register", json={
        "email": "stud@university.kz", "full_name": "Студент Тестов",
        "password": "Student12345", "role": "student",
    })
    return {"Authorization": f"Bearer {_token(client, 'stud@university.kz', 'Student12345')}"}
