import os
import secrets
from uuid import uuid4

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import create_app


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = os.getenv("TEST_DATABASE_URL") or dotenv_values(".env").get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("Set TEST_DATABASE_URL in .env or the environment (PostgreSQL required).")
    if make_url(url).drivername != "postgresql+psycopg":
        pytest.fail("TEST_DATABASE_URL must be a PostgreSQL psycopg URL.")
    return url


@pytest.fixture
def settings(test_database_url):
    return Settings(database_url=test_database_url, jwt_secret=secrets.token_hex(32), _env_file=None)


@pytest.fixture
def db_engine(test_database_url):
    # Each test gets its own schema. No production/public tables are dropped.
    engine = create_engine(test_database_url, hide_parameters=True, pool_pre_ping=True)
    schema = "test_" + uuid4().hex
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    isolated_engine = engine.execution_options(schema_translate_map={None: schema})
    try:
        Base.metadata.create_all(isolated_engine)
        yield isolated_engine
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        engine.dispose()


@pytest.fixture
def app_factory(db_engine, settings):
    def override_db():
        with Session(db_engine, expire_on_commit=False) as session:
            yield session

    def factory():
        application = create_app()
        application.dependency_overrides[get_db] = override_db
        application.dependency_overrides[get_settings] = lambda: settings
        return application

    return factory


@pytest.fixture
def client(app_factory):
    with TestClient(app_factory()) as test_client:
        yield test_client
