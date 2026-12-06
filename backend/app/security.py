"""Password hashing, JWT tokens and API-key encryption."""

from __future__ import annotations

import base64
import hashlib
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt
from passlib.context import CryptContext

_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _pwd.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _pwd.verify(password, password_hash)
    except ValueError:
        return False


def create_token(user_id: str, role: str, secret: str, expire_minutes: int) -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=expire_minutes)
    return jwt.encode({"sub": user_id, "role": role, "exp": expires}, secret, algorithm=ALGORITHM)


def decode_token(token: str, secret: str) -> dict | None:
    try:
        return jwt.decode(token, secret, algorithms=[ALGORITHM])
    except JWTError:
        return None


class SecretBox:
    """Encrypts API keys at rest. Uses FERNET_KEY, or a key derived from JWT_SECRET."""

    def __init__(self, fernet_key: str, fallback_secret: str) -> None:
        key = (
            fernet_key.encode()
            if fernet_key
            else base64.urlsafe_b64encode(hashlib.sha256(("smartlight:" + fallback_secret).encode()).digest())
        )
        self._fernet = Fernet(key)

    def encrypt(self, value: str) -> str:
        return self._fernet.encrypt(value.encode()).decode()

    def decrypt(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode()).decode()
        except InvalidToken as exc:
            raise ValueError("Cannot decrypt API key (FERNET_KEY/JWT_SECRET changed?)") from exc


def key_hint(api_key: str) -> str:
    return "…" + api_key[-4:] if len(api_key) >= 4 else "…"
