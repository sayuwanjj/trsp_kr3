from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Role(str, Enum):
    admin = "admin"
    user = "user"
    guest = "guest"


class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Username must not be empty")
        return normalized


class User(UserBase):
    password: str = Field(..., min_length=4, max_length=128)


class RegisterUser(User):
    role: Role = Role.user


class UserInDB(UserBase):
    hashed_password: str
    role: Role = Role.user


class MessageResponse(BaseModel):
    message: str


class BasicLoginResponse(BaseModel):
    message: str
    secret: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ResourceIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=100)
    content: str = Field(..., min_length=1, max_length=500)


class Resource(ResourceIn):
    id: int
    created_by: str


class TodoBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(..., min_length=1, max_length=1000)

    @field_validator("title", "description")
    @classmethod
    def normalize_text_fields(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Field must not be empty")
        return normalized


class TodoCreate(TodoBase):
    pass


class TodoUpdate(TodoBase):
    completed: bool


class Todo(TodoBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    completed: bool = False
