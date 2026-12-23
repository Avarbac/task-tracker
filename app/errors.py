from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas import ErrorResponse

ERRORS = {
    401: ("unauthorized", "Invalid or missing credentials"),
    404: ("not_found", "Resource not found"),
    405: ("method_not_allowed", "Method not allowed"),
    409: ("email_conflict", "Email already registered"),
    422: ("validation_error", "Invalid request data"),
    500: ("internal_error", "Internal server error"),
}


def error_responses(*codes: int) -> dict:
    return {code: {"model": ErrorResponse, "description": ERRORS[code][1]} for code in codes}


def unauthorized() -> HTTPException:
    return HTTPException(status_code=401, headers={"WWW-Authenticate": "Bearer"})


def error_body(status_code: int) -> dict:
    code, message = ERRORS.get(status_code, ("request_error", "Request failed"))
    return {"error": {"code": code, "message": message}}


def configure_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def handle_http(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(error_body(exc.status_code), status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        # Do not return raw request input: a validation failure could contain a password.
        return JSONResponse(error_body(422), status_code=422)

    @app.exception_handler(Exception)
    async def handle_unexpected(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(error_body(500), status_code=500)
