from typing import Annotated

from fastapi import Body, Depends, FastAPI, HTTPException, Request, status
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from sqlalchemy.orm import Session

from app.config import Mode, Settings, get_settings
from app.db import (
    TodoRecord,
    create_database_engine,
    create_demo_resources,
    create_demo_users,
    create_resource_counter,
    create_session_factory,
    get_db_session,
)
from app.models import (
    BasicLoginResponse,
    MessageResponse,
    RegisterUser,
    Resource,
    ResourceIn,
    Role,
    Todo,
    TodoCreate,
    TodoUpdate,
    TokenResponse,
    User,
    UserInDB,
)
from app.security import (
    AuthFailureReason,
    auth_user,
    authenticate_user,
    create_access_token,
    get_current_user,
    find_user_by_username_secure,
    get_password_hash,
    require_permission,
    require_roles,
    verify_docs_credentials,
)



def rate_limit_key(request: Request) -> str:
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "anonymous"


async def rate_limit_exception_handler(
    request: Request,
    exc: RateLimitExceeded,
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": "Too many requests"},
    )



def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    app = FastAPI(
        title="FastAPI Auth Project",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    limiter = Limiter(key_func=rate_limit_key, default_limits=[])
    app.state.limiter = limiter
    app.state.settings = settings
    app.state.users_db = create_demo_users(get_password_hash)
    app.state.resources_db = create_demo_resources()
    app.state.resource_id_counter = create_resource_counter(start=2)
    app.state.db_engine = create_database_engine(settings.database_url)
    app.state.session_factory = create_session_factory(app.state.db_engine)
    app.state.database_initialized = False

    app.add_exception_handler(RateLimitExceeded, rate_limit_exception_handler)

    @app.get("/health", response_model=MessageResponse)
    async def healthcheck() -> MessageResponse:
        return MessageResponse(message="OK")

    @app.post(
        "/todos",
        response_model=Todo,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_todo(
        payload: TodoCreate,
        db: Annotated[Session, Depends(get_db_session)],
    ) -> TodoRecord:
        todo = TodoRecord(
            title=payload.title,
            description=payload.description,
            completed=False,
        )
        db.add(todo)
        db.commit()
        db.refresh(todo)
        return todo

    @app.get("/todos/{todo_id}", response_model=Todo)
    async def read_todo(
        todo_id: int,
        db: Annotated[Session, Depends(get_db_session)],
    ) -> TodoRecord:
        todo = db.get(TodoRecord, todo_id)
        if todo is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Todo not found",
            )
        return todo

    @app.put("/todos/{todo_id}", response_model=Todo)
    @app.post("/todos/{todo_id}", response_model=Todo, include_in_schema=False)
    async def update_todo(
        todo_id: int,
        payload: TodoUpdate,
        db: Annotated[Session, Depends(get_db_session)],
    ) -> TodoRecord:
        todo = db.get(TodoRecord, todo_id)
        if todo is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Todo not found",
            )

        todo.title = payload.title
        todo.description = payload.description
        todo.completed = payload.completed

        db.add(todo)
        db.commit()
        db.refresh(todo)
        return todo

    @app.delete("/todos/{todo_id}", response_model=MessageResponse)
    async def delete_todo(
        todo_id: int,
        db: Annotated[Session, Depends(get_db_session)],
    ) -> MessageResponse:
        todo = db.get(TodoRecord, todo_id)
        if todo is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Todo not found",
            )

        db.delete(todo)
        db.commit()
        return MessageResponse(message="Todo deleted")

    @app.post(
        "/register",
        response_model=MessageResponse,
        status_code=status.HTTP_201_CREATED,
    )
    @limiter.limit("1/minute")
    async def register(
        request: Request,
        payload: RegisterUser = Body(...),
    ) -> MessageResponse:
        users_db: dict[str, UserInDB] = request.app.state.users_db
        existing_user = find_user_by_username_secure(payload.username, users_db)
        if existing_user is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User already exists",
            )

        users_db[payload.username] = UserInDB(
            username=payload.username,
            hashed_password=get_password_hash(payload.password),
            role=payload.role,
        )
        return MessageResponse(message="New user created")

    @app.get("/login", response_model=BasicLoginResponse)
    async def basic_login(
        current_user: Annotated[UserInDB, Depends(auth_user)],
    ) -> BasicLoginResponse:
        return BasicLoginResponse(
            message=f"Welcome, {current_user.username}!",
            secret="You got my secret, welcome",
        )

    @app.post("/login", response_model=TokenResponse)
    @limiter.limit("5/minute")
    async def jwt_login(
        request: Request,
        payload: User = Body(...),
    ) -> TokenResponse:
        users_db: dict[str, UserInDB] = request.app.state.users_db
        user, reason = authenticate_user(
            username=payload.username,
            password=payload.password,
            users_db=users_db,
        )

        if user is None and reason == AuthFailureReason.NOT_FOUND:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        if user is None and reason == AuthFailureReason.BAD_PASSWORD:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authorization failed",
            )

        token = create_access_token(
            data={"sub": user.username, "role": user.role},
            request=request,
        )
        return TokenResponse(access_token=token)

    @app.get("/protected_resource", response_model=MessageResponse)
    async def protected_resource(
        current_user: Annotated[UserInDB, Depends(require_roles(Role.admin, Role.user))],
    ) -> MessageResponse:
        return MessageResponse(message="Access granted")

    @app.get("/users/me")
    async def users_me(
        current_user: Annotated[UserInDB, Depends(get_current_user)],
    ) -> dict[str, str]:
        return {"username": current_user.username, "role": current_user.role}

    @app.post(
        "/resources",
        response_model=Resource,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_resource(
        request: Request,
        payload: ResourceIn,
        current_user: Annotated[UserInDB, Depends(require_permission("create"))],
    ) -> Resource:
        resource_id = next(request.app.state.resource_id_counter)
        resource = Resource(
            id=resource_id,
            title=payload.title,
            content=payload.content,
            created_by=current_user.username,
        )
        request.app.state.resources_db[resource_id] = resource
        return resource

    @app.get("/resources/{resource_id}", response_model=Resource)
    async def read_resource(
        request: Request,
        resource_id: int,
        current_user: Annotated[UserInDB, Depends(require_permission("read"))],
    ) -> Resource:
        resource = request.app.state.resources_db.get(resource_id)
        if resource is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resource not found",
            )
        return resource

    @app.put("/resources/{resource_id}", response_model=Resource)
    async def update_resource(
        request: Request,
        resource_id: int,
        payload: ResourceIn,
        current_user: Annotated[UserInDB, Depends(require_permission("update"))],
    ) -> Resource:
        resource = request.app.state.resources_db.get(resource_id)
        if resource is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resource not found",
            )

        updated = Resource(
            id=resource_id,
            title=payload.title,
            content=payload.content,
            created_by=resource.created_by,
        )
        request.app.state.resources_db[resource_id] = updated
        return updated

    @app.delete("/resources/{resource_id}", response_model=MessageResponse)
    async def delete_resource(
        request: Request,
        resource_id: int,
        current_user: Annotated[UserInDB, Depends(require_permission("delete"))],
    ) -> MessageResponse:
        resource = request.app.state.resources_db.get(resource_id)
        if resource is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resource not found",
            )
        del request.app.state.resources_db[resource_id]
        return MessageResponse(message="Resource deleted")

    if settings.mode == Mode.DEV:

        @app.get("/openapi.json", include_in_schema=False)
        async def openapi_schema(
            _: Annotated[str, Depends(verify_docs_credentials)],
        ) -> JSONResponse:
            return JSONResponse(app.openapi())

        @app.get("/docs", include_in_schema=False)
        async def swagger_docs(
            _: Annotated[str, Depends(verify_docs_credentials)],
        ):
            return get_swagger_ui_html(
                openapi_url="/openapi.json",
                title=f"{app.title} - Swagger UI",
            )

    return app


try:
    app = create_app()
except ValidationError as exc:  # pragma: no cover
    raise RuntimeError("Invalid configuration. MODE must be DEV or PROD.") from exc
