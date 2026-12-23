"""Accounts: password hashing, sign-in sessions and the check that protects every project."""
import hashlib
import hmac
import secrets
import time

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import db

SESSION_SECONDS = 7 * 24 * 60 * 60
MAX_FAILURES, LOCK_SECONDS = 5, 60
_failures: dict[str, list[float]] = {}  # email -> times of recent wrong passwords


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{_scrypt(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, expected = stored.split(":")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)), bytes.fromhex(expected))


NOBODY = hash_password(secrets.token_hex())  # makes unknown emails take as long as wrong passwords


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_session(user: db.User) -> dict:
    token = secrets.token_urlsafe(32)  # only its hash is stored
    db.add_session(_token_hash(token), user.id, time.time() + SESSION_SECONDS)
    return {"token": token, "name": user.name}


def sign_up(name: str, email: str, password: str) -> dict:
    user = db.add_user(name.strip(), email.lower(), hash_password(password))
    if not user:
        raise HTTPException(409, "This email already has an account. Sign in instead.")
    return new_session(user)


def sign_in(email: str, password: str) -> dict:
    email = email.lower()
    recent = [t for t in _failures.get(email, []) if t > time.time() - LOCK_SECONDS]
    if len(recent) >= MAX_FAILURES:
        raise HTTPException(429, "Too many wrong passwords. Wait a minute and try again.")
    user = db.find_user(email)
    if not check_password(password, user.password if user else NOBODY) or not user:
        _failures[email] = recent + [time.time()]
        raise HTTPException(401, "Wrong email or password")
    _failures.pop(email, None)
    return new_session(user)


def token(header: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))) -> str:
    return _token_hash(header.credentials) if header else ""


def current_user(token_hash: str = Depends(token)) -> db.User:
    user = db.session_user(token_hash, time.time())
    if not user:
        raise HTTPException(401, "Please sign in")
    return user
