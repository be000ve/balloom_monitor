from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import TOKEN_EXPIRE_HOURS
from app.database import get_db
from app.models import AuthToken, User, utc_now


bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        120_000,
    ).hex()
    return f"{salt}${password_hash}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_hash = stored_hash.split("$", 1)
    except ValueError:
        return False
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        120_000,
    ).hex()
    return secrets.compare_digest(password_hash, expected_hash)


def issue_token(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    auth_token = AuthToken(
        token=token,
        user_id=user.id,
        expires_at=utc_now() + timedelta(hours=TOKEN_EXPIRE_HOURS),
    )
    db.add(auth_token)
    db.commit()
    return token


def get_user_by_token(db: Session, token: str) -> User | None:
    stmt = (
        select(AuthToken)
        .where(AuthToken.token == token)
        .where(AuthToken.expires_at > utc_now())
    )
    auth_token = db.execute(stmt).scalar_one_or_none()
    if not auth_token:
        return None
    return auth_token.user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录或登录已失效。",
        )
    user = get_user_by_token(db, credentials.credentials)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录状态无效，请重新登录。",
        )
    return user


def require_roles(*roles: str):
    def checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="当前账号没有该操作权限。",
            )
        return current_user

    return checker

