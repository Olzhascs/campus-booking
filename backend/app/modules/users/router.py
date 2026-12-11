"""Точка подключения модуля Users & Resource Management (Участник №1).
app/main.py подключает переменную `router` автоматически."""
from fastapi import APIRouter

from app.modules.users.routers import auth, resource_types, resources, users

router = APIRouter()
router.include_router(auth.router)
router.include_router(users.router)
router.include_router(resource_types.router)
router.include_router(resources.router)
