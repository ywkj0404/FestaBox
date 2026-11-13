# =====================================================================================
# tests/tourapi/test_tourapi_client.py
# tourapi/client.py, tourapi/schemas.py 테스트
# (저장한 실제 응답 파싱, 요청 파라미터, 페이지 순회, 에러 코드 매핑)
#
# load_fixture, fixture_items, make_client fixture는 tests/tourapi/conftest.py에 정의
# 실제 TourAPI는 호출하지 않음 (httpx.MockTransport 사용)
# =====================================================================================

import json
import logging

import httpx
import pytest

from festa_box.core.error_codes import ErrorCode
from festa_box.tourapi.client import (
    RESULT_CODE_MAP,
    TourApiError,
    map_result_code,
    normalize_result_code,
)
from festa_box.tourapi.schemas import SearchFestivalParams


def json_response(body, status: int = 200) -> httpx.Response:
    return httpx.Response(status, text=json.dumps(body))


def page_body(items, total: int, page: int = 1, code: str = "0000") -> dict:
    """
    (items, total, page, code) -> dict
    {"response": {header, body}} 형식의 정상 응답 본문 생성
    """
    return {
        "response": {
            "header": {"resultCode": code, "resultMsg": "OK"},
            "body": {
                "items": {"item": items} if items else "",
                "numOfRows": len(items),
                "pageNo": page,
                "totalCount": total,
            },
        }
    }


def first_page_only(text: str):
    """
    (text) -> handler
    1페이지는 저장한 응답, 2페이지부터는 빈 페이지로 응답하는 handler
    (저장한 응답은 numOfRows=5라 totalCount가 커서 그대로 두면 계속 넘어감)
    """
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params["pageNo"] == "1":
            return httpx.Response(200, text=text)
        return json_response(page_body([], total=0))
    return handler


def raises_code(client_call, code: ErrorCode) -> TourApiError:
    """
    (client_call, code) -> TourApiError
    호출이 해당 내부 코드의 TourApiError를 일으키는지 확인
    """
    with pytest.raises(TourApiError) as exc_info:
        client_call()
    assert exc_info.value.error_code == code
    return exc_info.value


# ---- 저장한 실제 응답 파싱 ----

def test_fetch_regions_fixture(make_client, load_fixture, fixture_items):
    client = make_client(first_page_only(load_fixture("ldong_code")))

    regions = client.fetch_regions()

    assert len(regions) == len(fixture_items("ldong_code"))
    assert (regions[0].lDongRegnCd, regions[0].lDongSignguNm) == ("11", "종로구")


def test_search_festivals_fixture(make_client, load_fixture, fixture_items):
    client = make_client(first_page_only(load_fixture("search_festival")))

    festivals = client.search_festivals(2026)

    raw = fixture_items("search_festival")
    assert [f.contentid for f in festivals] == [str(item["contentid"]) for item in raw]
    assert all(len(f.eventstartdate) == 8 for f in festivals)
    assert all(len(f.modifiedtime) == 14 for f in festivals)


def test_fetch_intro_fixture(make_client, load_fixture, fixture_items):
    text = load_fixture("detail_intro")
    client = make_client(lambda req: httpx.Response(200, text=text))

    intro = client.fetch_intro("4151220")

    raw = fixture_items("detail_intro")[0]
    assert intro.contentid == raw["contentid"]
    assert intro.sponsor1 == raw["sponsor1"]
    assert intro.eventhomepage is None      # "" → None


def test_fetch_images_fixture(make_client, load_fixture, fixture_items):
    text = load_fixture("detail_image")
    client = make_client(lambda req: httpx.Response(200, text=text))

    images = client.fetch_images("4151220")

    raw_urls = [item["originimgurl"] for item in fixture_items("detail_image")]
    assert [img.originimgurl for img in images] == raw_urls


def test_no_data_fixture(make_client, load_fixture):
    # 없는 contentId: resultCode는 0000, items는 ""
    client = make_client(lambda req: httpx.Response(200, text=load_fixture("no_data")))

    assert client.fetch_intro("0") is None
    assert client.fetch_images("0") == []


def test_result_code_03_is_empty(make_client):
    body = {"response": {"header": {"resultCode": "03", "resultMsg": "NODATA_ERROR"}}}
    client = make_client(lambda req: json_response(body))

    assert client.fetch_images("1") == []


def test_missing_param_fixture(make_client, load_fixture):
    client = make_client(
        lambda req: httpx.Response(200, text=load_fixture("error_missing_param"))
    )
    err = raises_code(
        lambda: client.search_festivals(2026), ErrorCode.TOUR_MISSING_PARAM
    )
    assert err.result_code == "11"
    assert err.endpoint == "searchFestival2"


def test_invalid_key_fixture(make_client, load_fixture):
    # 게이트웨이 에러는 HTTP 403이어도 returnReasonCode로 매핑
    client = make_client(
        lambda req: httpx.Response(403, text=load_fixture("error_invalid_key"))
    )
    err = raises_code(client.fetch_regions, ErrorCode.TOUR_KEY_NOT_REGISTERED)
    assert err.result_code == "30"


# ---- 요청 파라미터 ----

def test_request_query_params(make_client):
    requests: list[httpx.Request] = []

    def handler(request):
        requests.append(request)
        return json_response(page_body([], total=0))

    # 인코딩된 키(%2B)를 넣어도 한 번만 인코딩되어 전송
    client = make_client(handler, service_key="abc%2Bdef%3D%3D", num_of_rows=10)
    client.search_festivals(2026)

    params = requests[0].url.params
    assert requests[0].url.path.endswith("/searchFestival2")
    assert params["serviceKey"] == "abc+def=="
    assert params["_type"] == "json"
    assert params["numOfRows"] == "10"
    assert params["eventStartDate"] == "20260101"
    assert params["eventEndDate"] == "20261231"
    assert params["arrange"] == "C"
    assert "lDongRegnCd" not in params      # None 파라미터는 제외


def test_params_to_query_excludes_none():
    query = SearchFestivalParams(
        serviceKey="k", eventStartDate="20260101", eventEndDate="20261231"
    ).to_query()

    assert query["_type"] == "json"
    assert "response_type" not in query
    assert "lDongSignguCd" not in query


# ---- 페이지 순회 ----

def test_fetch_all_pages(make_client):
    pages = {
        "1": [{"contentid": "1"}, {"contentid": "2"}],
        "2": [{"contentid": "3"}],
    }
    requested: list[str] = []

    def handler(request):
        page = request.url.params["pageNo"]
        requested.append(page)
        return json_response(
            page_body(
                [{**i, "originimgurl": "u" + i["contentid"]} for i in pages[page]],
                total=3,
                page=int(page),
            )
        )

    images = make_client(handler, num_of_rows=2).fetch_images("1")

    assert requested == ["1", "2"]
    assert [img.contentid for img in images] == ["1", "2", "3"]


def test_single_item_as_dict(make_client):
    # 항목이 하나면 item이 list가 아닌 dict로 올 수 있음
    body = page_body([], total=1)
    body["response"]["body"]["items"] = {
        "item": {"contentid": 1, "originimgurl": "https://img/1.jpg"}
    }
    images = make_client(lambda req: json_response(body)).fetch_images("1")

    assert [img.contentid for img in images] == ["1"]   # 숫자도 문자열로


def test_invalid_items_skipped(make_client, fixture_items, caplog):
    valid = fixture_items("search_festival")[0]
    invalid = [
        {**valid, "contentid": "bad-region", "lDongRegnCd": ""},      # 필수값 ""
        {**valid, "contentid": "bad-date", "eventstartdate": "2026-1-1"},
    ]
    client = make_client(lambda req: json_response(page_body([valid, *invalid], 3)))

    with caplog.at_level(logging.WARNING):
        festivals = client.search_festivals(2026)

    assert [f.contentid for f in festivals] == [str(valid["contentid"])]
    assert caplog.text.count("TOUR_ITEM_INVALID") == 2


# ---- 에러 매핑 ----

@pytest.mark.parametrize(("code", "expected"), RESULT_CODE_MAP.items())
def test_result_code_mapping(make_client, code, expected):
    body = {"response": {"header": {"resultCode": code, "resultMsg": "ERR"}}}
    client = make_client(lambda req: json_response(body))

    err = raises_code(client.fetch_regions, expected)
    assert err.result_code == code


@pytest.mark.parametrize(
    ("code", "expected"),
    [("0000", "00"), ("00", "00"), ("0030", "30"), ("3", "03"), (" 22 ", "22")],
)
def test_normalize_result_code(code, expected):
    assert normalize_result_code(code) == expected


def test_unknown_result_code():
    assert map_result_code("77") == ErrorCode.TOUR_UNKNOWN


@pytest.mark.parametrize(
    ("xml", "expected"),
    [
        (
            "<OpenAPI_ServiceResponse><cmmMsgHeader>"
            "<errMsg>SERVICE ERROR</errMsg>"
            "<returnReasonCode>22</returnReasonCode>"
            "</cmmMsgHeader></OpenAPI_ServiceResponse>",
            ErrorCode.TOUR_LIMIT_EXCEEDED,
        ),
        (
            "<response><header><resultCode>21</resultCode>"
            "<resultMsg>TEMPORARILY_DISABLE</resultMsg></header></response>",
            ErrorCode.TOUR_KEY_TEMP_DISABLED,
        ),
        ("<response><header></header></response>", ErrorCode.TOUR_UNKNOWN),
        ("Unexpected errors", ErrorCode.TOUR_UNKNOWN),
    ],
)
def test_non_json_response(make_client, xml, expected):
    client = make_client(lambda req: httpx.Response(200, text=xml))
    raises_code(client.fetch_regions, expected)


@pytest.mark.parametrize(
    ("status", "expected"),
    [(500, ErrorCode.TOUR_HTTP_5XX), (503, ErrorCode.TOUR_HTTP_5XX),
     (404, ErrorCode.TOUR_HTTP_4XX)],
)
def test_http_status_error(make_client, status, expected):
    client = make_client(lambda req: json_response({"error": "x"}, status))
    raises_code(client.fetch_regions, expected)


def test_broken_json(make_client):
    client = make_client(lambda req: httpx.Response(200, text='{"response": {'))
    raises_code(client.fetch_regions, ErrorCode.TOUR_PARSE_ERROR)


@pytest.mark.parametrize(
    "body",
    [
        {"response": {"body": {}}},                                     # header 없음
        {"response": {"header": {"resultCode": "0000", "resultMsg": "OK"}}},  # body 없음
        [1, 2, 3],
    ],
)
def test_schema_error(make_client, body):
    client = make_client(lambda req: json_response(body))
    raises_code(client.fetch_regions, ErrorCode.TOUR_SCHEMA_ERROR)


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (httpx.ReadTimeout("timeout"), ErrorCode.TOUR_CONN_TIMEOUT),
        (httpx.ConnectError("dns"), ErrorCode.TOUR_CONN_FAILED),
    ],
)
def test_connection_error(make_client, exc, expected):
    def handler(request):
        raise exc

    err = raises_code(make_client(handler).fetch_regions, expected)
    assert err.cause is exc


def test_error_hides_service_key(make_client):
    body = {"response": {"header": {"resultCode": "22", "resultMsg": "LIMIT"}}}
    client = make_client(lambda req: json_response(body), service_key="secret-key")

    err = raises_code(client.fetch_regions, ErrorCode.TOUR_LIMIT_EXCEEDED)

    assert "serviceKey" not in err.params
    assert "secret-key" not in str(err)
    assert "secret-key" not in str(err.detail)
    assert err.params["lDongListYn"] == "Y"
