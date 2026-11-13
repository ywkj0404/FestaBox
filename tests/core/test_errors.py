# =====================================================================================
# tests/core/test_errors.py
# core/errors.py 테스트 (AppError, 전역 exception handler가 ErrorRes로 응답하는지)
#
# 일부러 예외를 일으키는 경로만 가진 테스트용 앱을 만들어 사용 (DB 사용 안 함)
# =====================================================================================

from typing import Annotated

import psycopg
import pytest
from fastapi import FastAPI, HTTPException, Query
from fastapi.testclient import TestClient
from sqlalchemy import exc as sa_exc

from festa_box.core.error_codes import ErrorCode, ErrorSource
from festa_box.core.errors import (
    AppError,
    db_error_to_app_error,
    register_exception_handlers,
)
from festa_box.schemas.admin import EventApprovalReq
from festa_box.schemas.event import EventListReq


def make_db_error(error_cls, orig: Exception | None = None):
    """
    (error_cls, orig) -> SQLAlchemyError
    SQLAlchemy DB 예외 생성 (orig는 DB 드라이버의 원래 예외)
    """
    return error_cls("SELECT 1", {}, orig or Exception("db error"))


@pytest.fixture(scope="module")
def client():
    """
    () -> TestClient
    전역 handler를 등록하고 예외를 일으키는 경로를 가진 테스트용 앱의 클라이언트
    미처리 예외도 응답으로 확인하기 위해 raise_server_exceptions=False
    """
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/app-error")
    def app_error():
        raise AppError(ErrorCode.EVENT_NOT_FOUND)

    @app.get("/app-error-custom")
    def app_error_custom():
        raise AppError(
            ErrorCode.REQ_INVALID_PARAM,
            "없는 지역 코드입니다",
            detail={"sd_code": "99"},
        )

    @app.get("/events")
    def list_events(params: Annotated[EventListReq, Query()]):
        return params.model_dump()

    @app.post("/approval")
    def approval(req: EventApprovalReq):
        return req.model_dump()

    @app.get("/integrity")
    def integrity():
        raise make_db_error(sa_exc.IntegrityError)

    @app.get("/db-down")
    def db_down():
        raise make_db_error(sa_exc.OperationalError)

    @app.get("/http-exception")
    def http_exception():
        raise HTTPException(status_code=418, detail="teapot")

    @app.get("/crash")
    def crash():
        raise ValueError("secret internal detail")

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def assert_error(res, http_status: int, code: str) -> dict:
    """
    (res, http_status, code) -> dict
    응답이 ErrorRes 형식이고 상태/코드가 맞는지 확인 후 본문 반환
    """
    body = res.json()
    assert res.status_code == http_status
    assert set(body) == {"code", "message", "detail"}
    assert body["code"] == code
    return body


# ---- AppError ----

def test_app_error_attributes():
    cause = ValueError("원인")
    err = AppError(ErrorCode.EVENT_NOT_FOUND, cause=cause)

    assert err.code == "EVENT_NOT_FOUND"
    assert err.http_status == 404
    assert err.message == "이벤트를 찾을 수 없습니다"   # 기본 메시지
    assert err.source == ErrorSource.REQUEST
    assert err.detail is None
    assert err.cause is cause
    assert str(err) == "EVENT_NOT_FOUND: 이벤트를 찾을 수 없습니다"


def test_app_error_response(client):
    body = assert_error(client.get("/app-error"), 404, "EVENT_NOT_FOUND")
    assert body["message"] == "이벤트를 찾을 수 없습니다"
    assert body["detail"] is None


def test_app_error_custom_message_and_detail(client):
    body = assert_error(client.get("/app-error-custom"), 400, "REQ_INVALID_PARAM")
    assert body["message"] == "없는 지역 코드입니다"
    assert body["detail"] == {"sd_code": "99"}


# ---- 요청 검증 오류 ----

def test_validation_error_422(client):
    body = assert_error(client.get("/events?page=abc"), 422, "REQ_VALIDATION_ERROR")
    [error] = body["detail"]["errors"]
    assert error["loc"] == ["query", "page"]
    assert error["type"] == "int_parsing"
    assert set(error) == {"loc", "msg", "type"}     # input, ctx는 내려주지 않음


def test_validation_error_missing_body(client):
    body = assert_error(client.post("/approval", json={}), 422, "REQ_VALIDATION_ERROR")
    assert body["detail"]["errors"][0]["type"] == "missing"


@pytest.mark.parametrize(
    "query",
    ["size=101", "sgg_code=110", "from_date=2026-05-03&to_date=2026-05-01"],
)
def test_schema_invalid_param_400(client, query):
    body = assert_error(client.get(f"/events?{query}"), 400, "REQ_INVALID_PARAM")
    assert body["detail"]["errors"][0]["type"] == "REQ_INVALID_PARAM"


def test_schema_error_message_from_schema(client):
    body = assert_error(client.get("/events?size=101"), 400, "REQ_INVALID_PARAM")
    assert body["message"] == "size는 100 이하여야 합니다"


def test_mixed_errors_are_422(client):
    # 형식 오류(page=0)와 값 오류(size=101)가 섞이면 형식 오류 우선
    body = assert_error(
        client.get("/events?page=0&size=101"), 422, "REQ_VALIDATION_ERROR"
    )
    types = {err["type"] for err in body["detail"]["errors"]}
    assert types == {"greater_than_equal", "REQ_INVALID_PARAM"}


def test_reject_reason_required_400(client):
    res = client.post("/approval", json={"approval_status": "REJECTED"})
    assert_error(res, 400, "REJECT_REASON_REQUIRED")


def test_invalid_status_transition_409(client):
    res = client.post("/approval", json={"approval_status": "PENDING"})
    assert_error(res, 409, "EVENT_INVALID_STATUS_TRANSITION")


# ---- 라우팅 404/405, 그 밖의 HTTPException ----

def test_route_not_found(client):
    assert_error(client.get("/nothing"), 404, "ROUTE_NOT_FOUND")


def test_method_not_allowed(client):
    res = client.delete("/app-error")
    assert_error(res, 405, "METHOD_NOT_ALLOWED")
    assert res.headers["allow"] == "GET"


def test_other_http_exception_keeps_status(client):
    body = assert_error(client.get("/http-exception"), 418, "REQ_INVALID_PARAM")
    assert body["message"] == "teapot"


# ---- DB 오류 ----

@pytest.mark.parametrize(
    ("error", "code"),
    [
        (make_db_error(sa_exc.IntegrityError), ErrorCode.DB_INTEGRITY_ERROR),
        (make_db_error(sa_exc.OperationalError), ErrorCode.DB_UNAVAILABLE),
        (
            make_db_error(sa_exc.OperationalError, psycopg.errors.QueryCanceled()),
            ErrorCode.DB_TIMEOUT,
        ),
        (sa_exc.TimeoutError("pool exhausted"), ErrorCode.DB_UNAVAILABLE),
        (sa_exc.InvalidRequestError("rollback failed"), ErrorCode.DB_TRANSACTION_ERROR),
    ],
)
def test_db_error_to_app_error(error, code):
    app_error = db_error_to_app_error(error)
    assert app_error.error_code == code
    assert app_error.cause is error


def test_db_integrity_error_response(client):
    assert_error(client.get("/integrity"), 409, "DB_INTEGRITY_ERROR")


def test_db_unavailable_response(client):
    assert_error(client.get("/db-down"), 503, "DB_UNAVAILABLE")


# ---- 미처리 예외 ----

def test_unexpected_error_500(client, caplog):
    body = assert_error(client.get("/crash"), 500, "INTERNAL_ERROR")

    # 상세 내용은 응답에 노출하지 않고 로그에만 남김
    assert body["message"] == "서버 내부 오류가 발생했습니다"
    assert "secret" not in str(body)
    assert "secret internal detail" in caplog.text
