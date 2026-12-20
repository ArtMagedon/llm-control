import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status

from .config import settings
from .database import db, utc_now

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def bootstrap_admin() -> None:
    with db.connect() as connection:
        count = connection.execute("SELECT COUNT(*) AS count FROM users").fetchone()["count"]
        if count:
            return
        if not settings.admin_password:
            raise RuntimeError("ADMIN_PASSWORD must be set on first startup")
        if len(settings.admin_password) < 14:
            raise RuntimeError("ADMIN_PASSWORD must contain at least 14 characters")
        connection.execute(
            "INSERT INTO users(username, password_hash, created_at) VALUES (?, ?, ?)",
            (settings.admin_username, hash_password(settings.admin_password), utc_now()),
        )


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(40)
    expires = (datetime.now(timezone.utc) + timedelta(seconds=settings.session_ttl_seconds)).isoformat()
    with db.connect() as connection:
        connection.execute(
            "INSERT INTO sessions(token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (digest(token), user_id, expires, utc_now()),
        )
    return token


def revoke_session(token: str | None) -> None:
    if token:
        with db.connect() as connection:
            connection.execute("DELETE FROM sessions WHERE token_hash = ?", (digest(token),))


def require_same_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if not origin:
        return
    parsed = urlsplit(origin)
    request_host = request.headers.get("host", "").lower()
    if (
        not parsed.scheme
        or not parsed.netloc
        or parsed.scheme.lower() != request.url.scheme.lower()
        or parsed.netloc.lower() != request_host
    ):
        raise HTTPException(status_code=403, detail="Invalid request origin")


async def require_admin(request: Request) -> dict:
    require_same_origin(request)
    token = request.cookies.get("llm_session")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    with db.connect() as connection:
        row = connection.execute(
            """SELECT users.id, users.username, sessions.expires_at
               FROM sessions JOIN users ON users.id=sessions.user_id
               WHERE sessions.token_hash=?""",
            (digest(token),),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Invalid session")
    if datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
        revoke_session(token)
        raise HTTPException(status_code=401, detail="Session expired")
    return {"id": row["id"], "username": row["username"]}


async def require_api_token(request: Request) -> dict:
    authorization = request.headers.get("authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer token required")
    token = authorization[7:].strip()
    if not token or len(token) > 512:
        raise HTTPException(status_code=401, detail="Invalid API token")
    with db.connect() as connection:
        row = connection.execute(
            "SELECT * FROM api_tokens WHERE token_hash=? AND revoked_at IS NULL AND disabled_at IS NULL",
            (digest(token),),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=401, detail="Invalid API token")
        if row["expires_at"] and datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
            raise HTTPException(status_code=401, detail="API token expired")
        connection.execute(
            "UPDATE api_tokens SET last_used_at=? WHERE id=?", (utc_now(), row["id"])
        )
    return {"id": row["id"], "name": row["name"], "prefix": row["prefix"]}
