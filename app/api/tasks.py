from uuid import UUID

from fastapi import APIRouter, Response, status

from app import services
from app.dependencies import CurrentUser, DbSession
from app.errors import error_responses
from app.schemas import TaskCreate, TaskResponse, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["Tasks"], responses=error_responses(401))


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED,
             responses=error_responses(422))
def create_task(data: TaskCreate, user: CurrentUser, db: DbSession) -> TaskResponse:
    return TaskResponse.model_validate(services.create_task(db, user.id, data))


@router.get("", response_model=list[TaskResponse])
def list_tasks(user: CurrentUser, db: DbSession) -> list[TaskResponse]:
    return [TaskResponse.model_validate(task) for task in services.list_tasks(db, user.id)]


@router.get("/{task_id}", response_model=TaskResponse, responses=error_responses(404, 422))
def read_task(task_id: UUID, user: CurrentUser, db: DbSession) -> TaskResponse:
    return TaskResponse.model_validate(services.get_owned_task(db, user.id, task_id))


@router.patch("/{task_id}", response_model=TaskResponse, responses=error_responses(404, 422))
def update_task(task_id: UUID, data: TaskUpdate, user: CurrentUser, db: DbSession) -> TaskResponse:
    return TaskResponse.model_validate(services.update_task(db, user.id, task_id, data))


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response,
               responses=error_responses(404, 422))
def delete_task(task_id: UUID, user: CurrentUser, db: DbSession) -> Response:
    services.delete_task(db, user.id, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
