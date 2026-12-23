from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Task, User
from app.schemas import RegisterRequest, TaskCreate, TaskUpdate
from app.security import hash_password, verify_password

# A fixed dummy hash for checking a password even if the email does not exist.
# It is generated at startup and is never stored in the database.
_DUMMY_HASH = hash_password("dummy-password-not-a-user")


def register_user(db: Session, data: RegisterRequest) -> User:
    if db.scalar(select(User.id).where(User.email == data.email)) is not None:
        raise HTTPException(status_code=409)
    user = User(email=data.email, password_hash=hash_password(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # PostgreSQL unique_violation; also catches races between two registrations.
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(status_code=409) from None
        raise
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email))
    verified = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    return user if user is not None and verified else None


def create_task(db: Session, owner_id: UUID, data: TaskCreate) -> Task:
    task = Task(owner_id=owner_id, **data.model_dump())
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def list_tasks(db: Session, owner_id: UUID) -> list[Task]:
    statement = select(Task).where(Task.owner_id == owner_id).order_by(Task.created_at, Task.id)
    return list(db.scalars(statement))


def get_owned_task(db: Session, owner_id: UUID, task_id: UUID) -> Task:
    # Both predicates are mandatory for all object operations, including PATCH and DELETE.
    task = db.scalar(select(Task).where(Task.id == task_id, Task.owner_id == owner_id))
    if task is None:
        raise HTTPException(status_code=404)
    return task


def update_task(db: Session, owner_id: UUID, task_id: UUID, data: TaskUpdate) -> Task:
    task = get_owned_task(db, owner_id, task_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(task, field, value)
    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, owner_id: UUID, task_id: UUID) -> None:
    task = get_owned_task(db, owner_id, task_id)
    db.delete(task)
    db.commit()
