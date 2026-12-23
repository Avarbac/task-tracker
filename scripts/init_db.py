"""Initialize the PostgreSQL schema. Safe to run repeatedly for a new project."""

from app import models  # noqa: F401 -- register ORM tables with Base.metadata
from app.config import get_settings
from app.database import Base, get_engine


def main() -> None:
    engine = get_engine(get_settings().database_url.get_secret_value())
    Base.metadata.create_all(engine)
    print("Database schema initialized.")


if __name__ == "__main__":
    main()
