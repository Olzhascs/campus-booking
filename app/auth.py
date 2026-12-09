"""Заглушка аутентификации.

Модуль Auth делает другой участник (JWT). Пока его нет, берём пользователя из
заголовков:  X-User-Id: 1   и   X-User-Role: user | admin
Когда Auth будет готов — меняется ТОЛЬКО функция get_current_user.
"""
from dataclasses import dataclass

from fastapi import Header, HTTPException


@dataclass
class CurrentUser:
    id: int
    role: str  # "user" | "admin"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def get_current_user(
    x_user_id: int = Header(...),
    x_user_role: str = Header("user"),
) -> CurrentUser:
    if x_user_role not in ("user", "admin"):
        raise HTTPException(401, "Invalid role")
    return CurrentUser(id=x_user_id, role=x_user_role)
