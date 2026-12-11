from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RoleName(str, Enum):
    student = "student"
    teacher = "teacher"
    admin = "admin"


# ---------- Roles ----------
class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str | None = None


# ---------- Auth / Users ----------
class UserRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: RoleName = RoleName.student


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    full_name: str
    is_active: bool
    created_at: datetime
    role: RoleOut


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=255)
    is_active: bool | None = None
    role: RoleName | None = None


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


# ---------- Resource types ----------
class ResourceTypeCreate(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    description: str | None = Field(default=None, max_length=255)


class ResourceTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str | None = None


# ---------- Resources ----------
class ResourceCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=2, max_length=255)
    building: str = Field(min_length=1, max_length=64)
    floor: int = Field(default=1, ge=-5, le=100)
    capacity: int = Field(ge=1, le=10000)
    description: str | None = None
    is_active: bool = True
    type_id: int


class ResourceUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=32)
    name: str | None = Field(default=None, min_length=2, max_length=255)
    building: str | None = Field(default=None, min_length=1, max_length=64)
    floor: int | None = Field(default=None, ge=-5, le=100)
    capacity: int | None = Field(default=None, ge=1, le=10000)
    description: str | None = None
    is_active: bool | None = None
    type_id: int | None = None


class ResourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    building: str
    floor: int
    capacity: int
    description: str | None = None
    is_active: bool
    created_at: datetime
    type: ResourceTypeOut


class ResourceList(BaseModel):
    total: int
    items: list[ResourceOut]
