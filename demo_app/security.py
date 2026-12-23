"""Password hashing, login sessions and permission checks."""
import hashlib
import hmac
import secrets
import time

from fastapi import Cookie, Depends, HTTPException

from database import connect

SESSION_SECONDS = 8 * 60 * 60


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{_hash(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, expected = stored.split(":")
    return hmac.compare_digest(_hash(password, bytes.fromhex(salt)), bytes.fromhex(expected))


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))
    db.execute("INSERT INTO sessions VALUES (?, ?, ?)",
               (_token_hash(token), user_id, time.time() + SESSION_SECONDS))
    return token


def end_session(db, token: str) -> None:
    db.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))


def current_user(session: str = Cookie(default="")) -> dict:
    with connect() as db:
        user = db.execute(
            "SELECT users.id, users.email, users.role FROM sessions JOIN users ON users.id = user_id "
            "WHERE token_hash = ? AND expires_at > ?", (_token_hash(session), time.time())).fetchone()
    if not user:
        raise HTTPException(401, "Please sign in")
    return dict(user)


def admin_user(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Only administrators can do this")
    return user
