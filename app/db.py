from __future__ import annotations

from itertools import count
from typing import Callable

from fastapi import HTTPException, Request, status
from sqlalchemy import Boolean, String, create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Resource, Role, UserInDB


PasswordHasher = Callable[[str], str]


class Base(DeclarativeBase):
    pass


class TodoRecord(Base):
    __tablename__ = "todos"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(1000))
    completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


def _is_in_memory_sqlite(database_url: str) -> bool:
    return database_url in {"sqlite://", "sqlite+pysqlite://"} or ":memory:" in database_url


def create_database_engine(database_url: str) -> Engine:
    engine_kwargs: dict[str, object] = {}

    if database_url.startswith("sqlite"):
        engine_kwargs["connect_args"] = {"check_same_thread": False}
        if _is_in_memory_sqlite(database_url):
            engine_kwargs["poolclass"] = StaticPool
    else:
        engine_kwargs["pool_pre_ping"] = True

    return create_engine(database_url, **engine_kwargs)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def ensure_database_initialized(request: Request) -> None:
    if request.app.state.database_initialized:
        return

    try:
        Base.metadata.create_all(bind=request.app.state.db_engine)
    except SQLAlchemyError as exc:  # pragma: no cover
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable",
        ) from exc

    request.app.state.database_initialized = True


def get_db_session(request: Request):
    ensure_database_initialized(request)

    session_factory: sessionmaker[Session] = request.app.state.session_factory
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def create_demo_users(get_password_hash: PasswordHasher) -> dict[str, UserInDB]:
    return {
        "admin": UserInDB(
            username="admin",
            hashed_password=get_password_hash("adminpass"),
            role=Role.admin,
        ),
        "user": UserInDB(
            username="user",
            hashed_password=get_password_hash("userpass"),
            role=Role.user,
        ),
        "guest": UserInDB(
            username="guest",
            hashed_password=get_password_hash("guestpass"),
            role=Role.guest,
        ),
    }


def create_demo_resources() -> dict[int, Resource]:
    return {
        1: Resource(
            id=1,
            title="Welcome resource",
            content="This is a seeded resource for RBAC testing.",
            created_by="admin",
        )
    }


def create_resource_counter(start: int = 2):
    return count(start)
