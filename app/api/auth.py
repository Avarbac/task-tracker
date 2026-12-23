from fastapi import APIRouter, status

from app.dependencies import AppSettings, DbSession
from app.errors import error_responses, unauthorized
from app.schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.security import create_access_token
from app.services import authenticate_user, register_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED,
             responses=error_responses(409, 422))
def register(data: RegisterRequest, db: DbSession) -> UserResponse:
    return UserResponse.model_validate(register_user(db, data))


@router.post("/login", response_model=TokenResponse, responses=error_responses(401, 422))
def login(data: LoginRequest, db: DbSession, settings: AppSettings) -> TokenResponse:
    user = authenticate_user(db, data.email, data.password)
    if user is None:
        raise unauthorized()
    return TokenResponse(access_token=create_access_token(user.id, settings))
