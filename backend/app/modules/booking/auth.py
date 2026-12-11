"""Аутентификация модуля Booking.

Раньше здесь была заглушка по заголовкам X-User-Id / X-User-Role.
Теперь пользователь берётся из JWT-токена модуля Users (Участник №1):
    Authorization: Bearer <access_token из POST /auth/login>
Роль admin может управлять чужими бронями, student/teacher — только своими.
"""
from dataclasses import dataclass

from fastapi import Depends

from app.modules.users.deps import get_current_user as get_jwt_user
from app.modules.users.models import User


@dataclass
class CurrentUser:
    id: int
    role: str  # student | teacher | admin

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def get_current_user(user: User = Depends(get_jwt_user)) -> CurrentUser:
    return CurrentUser(id=user.id, role=user.role.name)
