from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated, Any, Literal

import jwt
import bcrypt as bcrypt_package
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBasic,
    HTTPBasicCredentials,
    HTTPBearer,
)
from passlib.context import CryptContext

from app.models import Role, UserInDB

if not hasattr(bcrypt_package, "__about__") and hasattr(bcrypt_package, "__version__"):
    class _BcryptAbout:
        __version__ = bcrypt_package.__version__

    bcrypt_package.__about__ = _BcryptAbout()


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
basic_security = HTTPBasic(auto_error=False)
docs_security = HTTPBasic(auto_error=False)
bearer_security = HTTPBearer(auto_error=False)

ROLE_PERMISSIONS: dict[Role, set[str]] = {
    Role.admin: {"create", "read", "update", "delete"},
    Role.user: {"read", "update"},
    Role.guest: {"read"},
}


class AuthFailureReason:
    NOT_FOUND = "not_found"
    BAD_PASSWORD = "bad_password"


AuthResult = tuple[UserInDB | None, Literal["not_found", "bad_password"] | None]


def basic_auth_exception(detail: str = "Incorrect username or password") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Basic"},
    )



def bearer_auth_exception(detail: str = "Could not validate credentials") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )



def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)



def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)



def find_user_by_username_secure(
    username: str,
    users_db: dict[str, UserInDB],
) -> UserInDB | None:
    username_bytes = username.encode("utf-8")
    for stored_username, user in users_db.items():
        if secrets.compare_digest(stored_username.encode("utf-8"), username_bytes):
            return user
    return None



def authenticate_user(
    username: str,
    password: str,
    users_db: dict[str, UserInDB],
) -> AuthResult:
    user = find_user_by_username_secure(username=username, users_db=users_db)
    if user is None:
        pwd_context.dummy_verify()
        return None, AuthFailureReason.NOT_FOUND

    if not verify_password(password, user.hashed_password):
        return None, AuthFailureReason.BAD_PASSWORD

    return user, None



def create_access_token(data: dict[str, Any], request: Request) -> str:
    settings = request.app.state.settings
    expire_at = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    payload = data.copy()
    payload.update({"exp": expire_at})
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)



def auth_user(
    request: Request,
    credentials: Annotated[HTTPBasicCredentials | None, Depends(basic_security)],
) -> UserInDB:
    if credentials is None or not credentials.username or not credentials.password:
        raise basic_auth_exception("Missing credentials")

    users_db: dict[str, UserInDB] = request.app.state.users_db
    user, _reason = authenticate_user(
        username=credentials.username,
        password=credentials.password,
        users_db=users_db,
    )
    if user is None:
        raise basic_auth_exception()

    return user



def verify_docs_credentials(
    request: Request,
    credentials: Annotated[HTTPBasicCredentials | None, Depends(docs_security)],
) -> str:
    settings = request.app.state.settings

    if credentials is None or not credentials.username or not credentials.password:
        raise basic_auth_exception("Docs authentication required")

    username_ok = secrets.compare_digest(
        credentials.username.encode("utf-8"), settings.docs_user.encode("utf-8")
    )
    password_ok = secrets.compare_digest(
        credentials.password.encode("utf-8"), settings.docs_password.encode("utf-8")
    )

    if not (username_ok and password_ok):
        raise basic_auth_exception("Incorrect docs username or password")

    return credentials.username



def get_current_user(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_security),
    ],
) -> UserInDB:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise bearer_auth_exception("Missing bearer token")

    settings = request.app.state.settings

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise bearer_auth_exception("Token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise bearer_auth_exception("Invalid token") from exc

    username = payload.get("sub")
    if not isinstance(username, str) or not username:
        raise bearer_auth_exception("Invalid token payload")

    users_db: dict[str, UserInDB] = request.app.state.users_db
    user = find_user_by_username_secure(username=username, users_db=users_db)
    if user is None:
        raise bearer_auth_exception("User not found")

    return user



def require_roles(*allowed_roles: Role):
    def checker(
        current_user: Annotated[UserInDB, Depends(get_current_user)],
    ) -> UserInDB:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return checker



def require_permission(permission: str):
    def checker(
        current_user: Annotated[UserInDB, Depends(get_current_user)],
    ) -> UserInDB:
        permissions = ROLE_PERMISSIONS.get(current_user.role, set())
        if permission not in permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return checker
