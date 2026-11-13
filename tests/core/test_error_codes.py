# =====================================================================================
# tests/core/test_error_codes.py
# core/error_codes.py 테스트 (README Error 섹션의 코드가 빠짐없이 정의됐는지)
# =====================================================================================

import pytest

from festa_box.core.error_codes import ErrorCode, ErrorSource

# README Error 섹션 표의 내부 코드와 HTTP 상태 (client에 응답하는 코드만)
CLIENT_CODES = {
    "REQ_VALIDATION_ERROR": 422,
    "REQ_INVALID_PARAM": 400,
    "EVENT_NOT_FOUND": 404,
    "REGION_NOT_FOUND": 404,
    "ROUTE_NOT_FOUND": 404,
    "METHOD_NOT_ALLOWED": 405,
    "EVENT_REQUEST_DUPLICATE": 409,
    "EVENT_INVALID_STATUS_TRANSITION": 409,
    "REJECT_REASON_REQUIRED": 400,
    "ADMIN_UNAUTHORIZED": 401,
    "DB_UNAVAILABLE": 503,
    "DB_TIMEOUT": 503,
    "DB_INTEGRITY_ERROR": 409,
    "DB_TRANSACTION_ERROR": 500,
    "INTERNAL_ERROR": 500,
}

# README Error 섹션 표의 내부 코드 중 client에 노출하지 않는 코드
INTERNAL_CODES = [
    "TOUR_APPLICATION_ERROR", "TOUR_DB_ERROR", "TOUR_HTTP_ERROR", "TOUR_TIMEOUT",
    "TOUR_INVALID_PARAM", "TOUR_MISSING_PARAM", "TOUR_SERVICE_NOT_FOUND",
    "TOUR_ACCESS_DENIED", "TOUR_KEY_TEMP_DISABLED", "TOUR_LIMIT_EXCEEDED",
    "TOUR_KEY_NOT_REGISTERED", "TOUR_KEY_EXPIRED", "TOUR_IP_NOT_ALLOWED",
    "TOUR_UNSIGNED_CALL", "TOUR_UNKNOWN",
    "TOUR_CONN_TIMEOUT", "TOUR_CONN_FAILED", "TOUR_HTTP_5XX", "TOUR_HTTP_4XX",
    "TOUR_NON_JSON", "TOUR_PARSE_ERROR", "TOUR_SCHEMA_ERROR", "TOUR_ITEM_INVALID",
    "TOUR_ITEM_DATE_RANGE", "TOUR_REGION_UNKNOWN",
    "SYNC_ALREADY_RUNNING", "SYNC_DEFERRED", "SYNC_PARTIAL_FAILURE", "SYNC_ABORTED",
    "CONFIG_ERROR",
]


def test_all_readme_codes_defined():
    assert {code.code for code in ErrorCode} == set(CLIENT_CODES) | set(INTERNAL_CODES)


@pytest.mark.parametrize(("name", "http_status"), CLIENT_CODES.items())
def test_client_code_http_status(name, http_status):
    assert ErrorCode[name].http_status == http_status


@pytest.mark.parametrize("name", INTERNAL_CODES)
def test_internal_code_is_500(name):
    assert ErrorCode[name].http_status == 500


def test_code_attributes():
    code = ErrorCode.EVENT_NOT_FOUND
    assert code.code == "EVENT_NOT_FOUND"
    assert code.message == "이벤트를 찾을 수 없습니다"
    assert code.source == ErrorSource.REQUEST


@pytest.mark.parametrize(
    ("prefix", "source"),
    [
        ("TOUR_", ErrorSource.TOURAPI),
        ("REQ_", ErrorSource.REQUEST),
        ("DB_", ErrorSource.DB),
        ("SYNC_", ErrorSource.SYNC),
    ],
)
def test_code_source_by_prefix(prefix, source):
    codes = [code for code in ErrorCode if code.code.startswith(prefix)]
    assert codes
    assert all(code.source == source for code in codes)
