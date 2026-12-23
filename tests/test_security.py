import secrets
from uuid import uuid4

import pytest

from app.config import Settings
from app.main import create_app
from app.security import InvalidToken, create_access_token, decode_access_token, hash_password, verify_password


def test_argon2id_hashes_are_salted():
    password = "StrongPass123!"
    first = hash_password(password)
    second = hash_password(password)
    assert first != second
    assert first.startswith("$argon2id$")
    assert verify_password(password, first)
    assert not verify_password("wrong", first)
    assert not verify_password(password, "bad-hash")


def test_jwt_uses_configured_secret():
    def config():
        return Settings(database_url="postgresql+psycopg://test:placeholder@localhost/test",
                        jwt_secret=secrets.token_hex(32), _env_file=None)

    issuer, different = config(), config()
    subject = uuid4()
    token = create_access_token(subject, issuer)
    assert decode_access_token(token, issuer) == subject
    with pytest.raises(InvalidToken):
        decode_access_token(token, different)


def test_openapi_documents_security_and_error_responses():
    spec = create_app().openapi()
    paths = spec["paths"]
    assert spec["components"]["securitySchemes"]["BearerAuth"]["scheme"] == "bearer"
    assert "security" not in paths["/auth/login"]["post"]
    assert "security" not in paths["/auth/register"]["post"]
    for path, method in [("/users/me", "get"), ("/tasks", "get"), ("/tasks", "post"),
                         ("/tasks/{task_id}", "get"), ("/tasks/{task_id}", "patch"), ("/tasks/{task_id}", "delete")]:
        operation = paths[path][method]
        assert operation["security"] == [{"BearerAuth": []}]
        assert "401" in operation["responses"]
