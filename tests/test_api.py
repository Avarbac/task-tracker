from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.security import verify_password

PASSWORD = "StrongPass123!"


def register(client, email="student@example.com", password=PASSWORD):
    return client.post("/auth/register", json={"email": email, "password": password})


def login(client, email="student@example.com", password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


def create_account(client, email="student@example.com"):
    created = register(client, email)
    assert created.status_code == 201
    response = login(client, email)
    assert response.status_code == 200
    return created.json(), {"Authorization": f"Bearer {response.json()['access_token']}"}


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code
    if status == 401:
        assert response.headers["www-authenticate"] == "Bearer"


def test_registration_hash_and_salt(client, db_engine):
    first = register(client)
    second = register(client, "another@example.com")
    assert first.status_code == second.status_code == 201
    assert set(first.json()) == {"id", "email", "created_at"}
    with Session(db_engine) as db:
        users = list(db.scalars(select(User)))
        assert len(users) == 2
        hashes = [user.password_hash for user in users]
        assert hashes[0] != hashes[1]
        assert all(h.startswith("$argon2id$") and h != PASSWORD for h in hashes)
        assert all(verify_password(PASSWORD, h) for h in hashes)


def test_duplicate_email_case_insensitive(client):
    assert register(client, "Student@example.com").status_code == 201
    assert_error(register(client, "student@EXAMPLE.com"), 409, "email_conflict")


def test_login_and_profile(client, settings):
    created, headers = create_account(client)
    token = headers["Authorization"].split()[1]
    claims = jwt.decode(token, settings.jwt_secret.get_secret_value(), algorithms=[settings.jwt_algorithm])
    assert claims["sub"] == created["id"]
    assert claims["exp"] > claims["iat"]
    assert set(claims) == {"sub", "exp", "iat"}
    profile = client.get("/users/me", headers=headers)
    assert profile.status_code == 200
    assert profile.json() == created


def test_wrong_credentials(client):
    assert register(client).status_code == 201
    invalid = login(client, password="wrong-password")
    missing = login(client, email="unknown@example.com")
    assert_error(invalid, 401, "unauthorized")
    assert_error(missing, 401, "unauthorized")
    assert invalid.json() == missing.json()
    assert "access_token" not in invalid.json()


@pytest.mark.parametrize("method,path,body", [
    ("GET", "/users/me", None),
    ("GET", "/tasks", None),
    ("POST", "/tasks", {"title": "Task"}),
    ("GET", f"/tasks/{uuid4()}", None),
    ("PATCH", f"/tasks/{uuid4()}", {"status": "done"}),
    ("DELETE", f"/tasks/{uuid4()}", None),
])
def test_all_protected_endpoints_require_token(client, method, path, body):
    kwargs = {"json": body} if body is not None else {}
    assert_error(client.request(method, path, **kwargs), 401, "unauthorized")


def test_invalid_and_expired_tokens(client, settings):
    user, headers = create_account(client)
    valid = headers["Authorization"].split()[1]
    header, payload, signature = valid.split(".")
    tampered = f"{header}.{payload}.{'B' if signature[0] == 'A' else 'A'}{signature[1:]}"
    now = datetime.now(timezone.utc)
    key = settings.jwt_secret.get_secret_value()
    claims = {"sub": user["id"], "iat": now - timedelta(minutes=2), "exp": now + timedelta(minutes=2)}
    sign = lambda payload: jwt.encode(payload, key, algorithm=settings.jwt_algorithm)

    invalid_tokens = [
        "not-a-jwt",
        tampered,
        sign({**claims, "exp": now - timedelta(minutes=1)}),
        sign({**claims, "sub": "not-a-uuid"}),
        sign({**claims, "sub": 123}),
        sign({**claims, "sub": str(uuid4())}),
        sign({"sub": user["id"], "iat": claims["iat"]}),
        sign({"iat": claims["iat"], "exp": claims["exp"]}),
        sign({**claims, "exp": []}),
        jwt.encode(claims, key="", algorithm="none"),
    ]
    for token in invalid_tokens:
        assert_error(client.get("/users/me", headers={"Authorization": f"Bearer {token}"}), 401, "unauthorized")
    assert_error(client.get("/tasks", headers={"Authorization": "Basic abc"}), 401, "unauthorized")


def test_own_task_crud(client):
    user, headers = create_account(client)
    created = client.post("/tasks", headers=headers, json={"title": "  My task  ", "description": "note"})
    assert created.status_code == 201
    task = created.json()
    assert task["owner_id"] == user["id"]
    assert task["title"] == "My task" and task["status"] == "new"
    assert task["created_at"] and task["updated_at"]
    path = f"/tasks/{task['id']}"
    assert client.get("/tasks", headers=headers).json() == [task]
    assert client.get(path, headers=headers).json() == task
    changed = client.patch(path, headers=headers, json={"status": "done", "description": None})
    assert changed.status_code == 200
    assert changed.json()["status"] == "done"
    assert changed.json()["description"] is None
    assert changed.json()["title"] == task["title"]
    assert changed.json()["owner_id"] == task["owner_id"]
    assert changed.json()["created_at"] == task["created_at"]
    deleted = client.delete(path, headers=headers)
    assert deleted.status_code == 204 and deleted.content == b""
    assert_error(client.get(path, headers=headers), 404, "not_found")
    assert client.get("/tasks", headers=headers).json() == []


def test_owner_isolation(client):
    _, alice = create_account(client, "alice@example.com")
    _, bob = create_account(client, "bob@example.com")
    task_a = client.post("/tasks", headers=alice, json={"title": "Alice task"}).json()
    task_b = client.post("/tasks", headers=bob, json={"title": "Bob task"}).json()
    assert client.get("/tasks", headers=alice).json() == [task_a]
    assert client.get("/tasks", headers=bob).json() == [task_b]
    path = f"/tasks/{task_a['id']}"
    assert_error(client.get(path, headers=bob), 404, "not_found")
    assert_error(client.patch(path, headers=bob, json={"title": "stolen"}), 404, "not_found")
    assert_error(client.delete(path, headers=bob), 404, "not_found")
    assert client.get(path, headers=alice).json() == task_a
    assert_error(client.get(f"/tasks/{uuid4()}", headers=bob), 404, "not_found")


def test_validation_and_no_password_leak(client):
    for email, password in [("broken", PASSWORD), ("a@example.com", "short")]:
        response = register(client, email, password)
        assert_error(response, 422, "validation_error")
        assert password not in response.text

    _, headers = create_account(client)
    invalid_create = [
        {"title": ""}, {"title": "   "}, {"title": "a" * 201}, {"title": "a\x00b"},
        {"title": "Valid", "status": "invalid"},
        {"title": "Valid", "description": "a\x00b"},
        {"title": "Valid", "owner_id": str(uuid4())},
    ]
    for data in invalid_create:
        assert_error(client.post("/tasks", headers=headers, json=data), 422, "validation_error")
    task = client.post("/tasks", headers=headers, json={"title": "Valid"}).json()
    path = f"/tasks/{task['id']}"
    for data in ({}, {"title": None}, {"status": None}, {"status": "bad"}, {"owner_id": str(uuid4())}):
        assert_error(client.patch(path, headers=headers, json=data), 422, "validation_error")
    assert_error(client.get("/tasks/not-a-uuid", headers=headers), 422, "validation_error")
    assert client.get(path, headers=headers).json() == task


def test_persistence_between_application_instances(client, app_factory, db_engine):
    _, headers = create_account(client)
    created = client.post("/tasks", headers=headers, json={"title": "Persistent task"}).json()
    # Close pooled database connections, then construct an independent API instance.
    db_engine.dispose()
    with TestClient(app_factory()) as restarted:
        response = restarted.get("/tasks", headers=headers)
        assert response.status_code == 200
        assert response.json() == [created]
