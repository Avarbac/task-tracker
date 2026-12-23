from fastapi import FastAPI

from app.api import auth, tasks, users
from app.errors import configure_error_handlers, error_responses


def create_app() -> FastAPI:
    application = FastAPI(
        title="Task Tracker API",
        version="1.0.0",
        description="Personal tasks with JWT authentication and owner-based authorization.",
        responses=error_responses(500),
    )
    configure_error_handlers(application)
    application.include_router(auth.router)
    application.include_router(users.router)
    application.include_router(tasks.router)
    return application


app = create_app()
