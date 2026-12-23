from fastapi import APIRouter

from app.dependencies import CurrentUser
from app.errors import error_responses
from app.schemas import UserResponse

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse, responses=error_responses(401))
def me(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user)
