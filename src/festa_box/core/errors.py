# =====================================================================================
# festa_box/core/errors.py
# AppError(서버 내부 예외 기본 클래스)와 전역 exception handler
# AppError, 요청 검증 오류, 404/405, DB 오류, 미처리 예외를 모두 ErrorRes로 응답
#
# main.py에서 register_exception_handlers()로 등록, 각 계층에서 AppError를 raise
# =====================================================================================

import logging
from typing import Any

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import exc as sa_exc
from starlette.exceptions import HTTPException as StarletteHTTPException

from festa_box.core.error_codes import ErrorCode, ErrorSource
from festa_box.schemas.error import ErrorRes

logger = logging.getLogger(__name__)

# 요청 검증 에러의 type이 이 코드들이면 422 대신 해당 코드로 응답 (schemas/common.py)
SCHEMA_ERROR_CODES = {
    code.name: code for code in ErrorCode if code.source == ErrorSource.REQUEST
}


class AppError(Exception):
    """
    서버 내부 예외 기본 클래스, 각 계층에서 ErrorCode와 함께 raise
    전역 handler가 ErrorRes로 바꿔 code의 HTTP 상태로 응답
    예) raise AppError(ErrorCode.EVENT_NOT_FOUND)
    """
    code: str                       # 내부 코드 (ErrorCode 멤버 이름)
    http_status: int                # 응답 HTTP 상태
    message: str                    # 사용자에게 보여줄 메시지
    source: ErrorSource             # 발생 위치
    detail: dict[str, Any] | None   # ErrorRes.detail로 내려줄 부가 정보
    cause: Exception | None         # 원인 예외 (로그용, client에 노출 안 함)

    def __init__(
        self,
        error_code: ErrorCode,
        message: str | None = None,
        *,
        detail: dict[str, Any] | None = None,
        cause: Exception | None = None,
    ):
        self.error_code = error_code
        self.code = error_code.code
        self.http_status = error_code.http_status
        self.message = message or error_code.message    # 없으면 기본 메시지
        self.source = error_code.source
        self.detail = detail
        self.cause = cause
        super().__init__(f"{self.code}: {self.message}")


def db_error_to_app_error(exc: sa_exc.SQLAlchemyError) -> AppError:
    """
    (exc) -> AppError
    SQLAlchemy 예외를 README의 DB 에러 코드로 변환
    """
    if isinstance(exc, sa_exc.IntegrityError):
        code = ErrorCode.DB_INTEGRITY_ERROR
    elif isinstance(exc, sa_exc.OperationalError) and isinstance(
        exc.orig, psycopg.errors.QueryCanceled
    ):
        code = ErrorCode.DB_TIMEOUT       # statement_timeout 등으로 쿼리 취소
    elif isinstance(exc, (sa_exc.OperationalError, sa_exc.TimeoutError)):
        code = ErrorCode.DB_UNAVAILABLE   # 연결 실패, 커넥션 풀 고갈(TimeoutError)
    else:
        code = ErrorCode.DB_TRANSACTION_ERROR
    return AppError(code, cause=exc)


def error_response(
    error_code: ErrorCode,
    message: str | None = None,
    detail: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """
    (error_code, message, detail, headers) -> JSONResponse
    ErrorRes 형식의 JSON 응답 생성
    """
    body = ErrorRes(
        code=error_code.code,
        message=message or error_code.message,
        detail=detail,
    )
    return JSONResponse(
        status_code=error_code.http_status,
        content=body.model_dump(),
        headers=headers,
    )


async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    """
    AppError → ErrorRes, 5xx는 원인 예외와 함께 에러 로그
    """
    if exc.http_status >= 500:
        logger.error(
            "%s %s → %s", request.method, request.url.path, exc, exc_info=exc.cause
        )
    return error_response(exc.error_code, exc.message, exc.detail)


async def handle_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """
    요청 검증 오류 → ErrorRes
    모든 에러가 스키마에서 지정한 내부 코드면 그 코드로(예: REQ_INVALID_PARAM 400),
    하나라도 형식 오류가 섞여 있으면 REQ_VALIDATION_ERROR(422)
    """
    # input, ctx는 큰 값이나 예외 객체가 들어 있을 수 있어 제외
    errors = [
        {"loc": list(err["loc"]), "msg": err["msg"], "type": err["type"]}
        for err in exc.errors()
    ]
    detail = {"errors": errors}

    if errors and all(err["type"] in SCHEMA_ERROR_CODES for err in errors):
        first = errors[0]
        return error_response(SCHEMA_ERROR_CODES[first["type"]], first["msg"], detail)
    return error_response(ErrorCode.REQ_VALIDATION_ERROR, detail=detail)


async def handle_http_exception(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """
    라우팅 단계의 HTTP 예외 → ErrorRes (없는 경로 404, 허용되지 않은 메서드 405)
    서버 코드에서는 HTTPException 대신 AppError를 사용
    """
    if exc.status_code == 404:
        return error_response(ErrorCode.ROUTE_NOT_FOUND, headers=exc.headers)
    if exc.status_code == 405:
        # Allow 헤더(허용 메서드 목록) 유지
        return error_response(ErrorCode.METHOD_NOT_ALLOWED, headers=exc.headers)

    # 그 밖의 상태는 원래 상태 코드를 유지하고 가까운 코드로 표시
    if exc.status_code >= 500:
        fallback = ErrorCode.INTERNAL_ERROR
    else:
        fallback = ErrorCode.REQ_INVALID_PARAM
    res = error_response(fallback, str(exc.detail), headers=exc.headers)
    res.status_code = exc.status_code
    return res


async def handle_db_error(
    request: Request, exc: sa_exc.SQLAlchemyError
) -> JSONResponse:
    """
    처리되지 않은 SQLAlchemy 예외 → DB 에러 코드의 ErrorRes
    """
    return await handle_app_error(request, db_error_to_app_error(exc))


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """
    처리되지 않은 모든 예외 → INTERNAL_ERROR(500)
    메시지는 일반 문구로 내려주고 상세는 로그에만 남김
    """
    logger.exception("%s %s → 처리되지 않은 예외", request.method, request.url.path)
    return error_response(ErrorCode.INTERNAL_ERROR)


def register_exception_handlers(app: FastAPI) -> None:
    """
    (app) -> None
    전역 exception handler를 앱에 등록
    """
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
    app.add_exception_handler(sa_exc.SQLAlchemyError, handle_db_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
