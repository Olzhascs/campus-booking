"""Создаёт таблицы, роли, типы помещений, админа и демо-аудитории."""
from sqlalchemy import select

from app.core.db import Base, WriteSession as SessionLocal, write_engine as engine
from app.modules.users.security import hash_password
from app.modules.users.models import Resource, ResourceType, Role, User

ROLES = [
    ("student", "Просмотр помещений и пользовательские функции"),
    ("teacher", "Просмотр помещений и функции преподавателя"),
    ("admin", "Полный контроль над пользователями и ресурсами"),
]

TYPES = [
    ("lecture_hall", "Лекционная аудитория"),
    ("lab", "Компьютерный класс / лаборатория"),
    ("meeting_room", "Переговорная"),
    ("gym", "Спортивный зал"),
]

DEMO_USERS = [
    ("admin@university.kz", "Администратор Системы", "Admin12345", "admin"),
    ("teacher@university.kz", "Преподаватель Иванов", "Teacher12345", "teacher"),
    ("student@university.kz", "Ермолаев Артем", "Student12345", "student"),
]

DEMO_RESOURCES = [
    ("A101", "Лекционная 101", "A", 1, 120, "lecture_hall"),
    ("A205", "Лекционная 205", "A", 2, 60, "lecture_hall"),
    ("B301", "Компьютерный класс 301", "B", 3, 25, "lab"),
    ("B302", "Лаборатория кибербезопасности", "B", 3, 16, "lab"),
    ("C110", "Переговорная 110", "C", 1, 8, "meeting_room"),
    ("D001", "Спортивный зал", "D", 0, 200, "gym"),
]


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for name, desc in ROLES:
            if not db.scalar(select(Role).where(Role.name == name)):
                db.add(Role(name=name, description=desc))
        db.commit()

        for name, desc in TYPES:
            if not db.scalar(select(ResourceType).where(ResourceType.name == name)):
                db.add(ResourceType(name=name, description=desc))
        db.commit()

        for email, full_name, password, role_name in DEMO_USERS:
            if db.scalar(select(User).where(User.email == email)):
                continue
            role = db.scalar(select(Role).where(Role.name == role_name))
            db.add(User(
                email=email,
                full_name=full_name,
                hashed_password=hash_password(password),
                role_id=role.id,
            ))
        db.commit()

        for code, name, building, floor, capacity, type_name in DEMO_RESOURCES:
            exists = db.scalar(
                select(Resource).where(Resource.building == building, Resource.code == code)
            )
            if exists:
                continue
            rt = db.scalar(select(ResourceType).where(ResourceType.name == type_name))
            db.add(Resource(
                code=code, name=name, building=building, floor=floor,
                capacity=capacity, type_id=rt.id,
            ))
        db.commit()

        print("Seed выполнен.")
        print("  admin@university.kz   / Admin12345")
        print("  teacher@university.kz / Teacher12345")
        print("  student@university.kz / Student12345")
    finally:
        db.close()


if __name__ == "__main__":
    main()
