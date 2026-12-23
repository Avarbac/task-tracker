from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from argon2.low_level import Type

from app.config import Settings

password_hasher = PasswordHasher(type=Type.ID)


def hash_password(password: str) -> str:
    # Argon2id generates a random salt automatically and stores it in the hash.
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def create_access_token(user_id: UUID, settings: Settings) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=settings.jwt_algorithm)


class InvalidToken(Exception):
    pass


def decode_access_token(token: str, settings: Settings) -> UUID:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )
        subject = payload["sub"]
        if not isinstance(subject, str):
            raise ValueError("Invalid subject")
        user_id = UUID(subject)
        if str(user_id) != subject:
            raise ValueError("Invalid subject")
        if type(payload["exp"]) is not int or type(payload["iat"]) is not int:
            raise ValueError("Invalid timestamp")
        if payload["exp"] <= payload["iat"]:
            raise ValueError("Invalid token lifetime")
        return user_id
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError, KeyError):
        raise InvalidToken from None
