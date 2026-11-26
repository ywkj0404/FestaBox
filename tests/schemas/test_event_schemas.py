# =====================================================================================
# tests/schemas/test_event_schemas.py
# schemas/event.py, schemas/region.py, schemas/common.py 테스트
# (진행 상태 계산, 모델 → 응답 변환, 요청 검증 규칙)
#
# today, region, event fixture는 tests/schemas/conftest.py에 정의
# =====================================================================================

from datetime import date, datetime

import pytest
from pydantic import ValidationError

from festa_box.schemas.event import (
    KST,
    EventCreateReq,
    EventDetailRes,
    EventListReq,
    EventRes,
    EventStatus,
    get_event_status,
    today_kst,
)
from festa_box.schemas.region import RegionListRes, RegionRes

# 필수값이 모두 들어 있는 이벤트 추가 요청 바디
VALID_CREATE = {
    "title": "새 축제",
    "start_date": "2026-05-01",
    "end_date": "2026-05-03",
    "lDongRegnCd": "11",
    "lDongSignguCd": "110",
}


def error_types(exc_info) -> list[str]:
    """
    (exc_info) -> list[str]
    ValidationError의 에러 type 목록 (내부 코드 또는 pydantic 기본 type)
    """
    return [err["type"] for err in exc_info.value.errors()]


# ---- EventStatus ----

@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2026, 4, 30), EventStatus.UPCOMING),
        (date(2026, 5, 1), EventStatus.ONGOING),     # 시작일 당일
        (date(2026, 5, 3), EventStatus.ONGOING),     # 종료일 당일
        (date(2026, 5, 4), EventStatus.ENDED),
    ],
)
def test_get_event_status(today, expected):
    assert get_event_status(date(2026, 5, 1), date(2026, 5, 3), today) == expected


def test_today_kst():
    assert today_kst() == datetime.now(KST).date()


# ---- Response 변환 ----

def test_region_res_from_model(region):
    res = RegionListRes(items=[RegionRes.model_validate(region)])
    assert res.model_dump() == {
        "items": [
            {"sd_code": "11", "sd_name": "서울특별시", "sgg_code": "110", "sgg_name": "종로구"}
        ]
    }


def test_event_res_from_model(event, today):
    res = EventRes.from_model(event, today)

    assert res.event_id == event.event_id
    assert res.status == EventStatus.ONGOING
    assert res.thumbnail_url == "https://img/2.jpg"     # is_poster = True인 이미지
    assert res.addr2 is None
    assert res.region.sgg_name == "종로구"


def test_event_res_without_poster(event, today):
    event.images = []
    assert EventRes.from_model(event, today).thumbnail_url is None


def test_event_detail_res_from_model(event, today):
    res = EventDetailRes.from_model(event, today)

    assert res.event.title == "테스트 축제"
    assert res.info.eventplace == "광화문 광장"
    assert res.info.program is None
    assert [img.is_poster for img in res.images] == [True, False]


def test_event_detail_res_without_info_and_images(event, today):
    event.info = None
    event.images = []

    res = EventDetailRes.from_model(event, today)

    assert res.info is None
    assert res.images == []


# ---- EventListReq (PageReq 포함) ----

def test_list_req_defaults():
    req = EventListReq()
    assert (req.page, req.size, req.sd_code, req.status) == (1, 20, None, None)


def test_list_req_max_size():
    assert EventListReq(size=100).size == 100


def test_list_req_size_over_max():
    with pytest.raises(ValidationError) as exc_info:
        EventListReq(size=101)
    assert error_types(exc_info) == ["REQ_INVALID_PARAM"]


@pytest.mark.parametrize("params", [{"page": 0}, {"size": 0}])
def test_list_req_page_size_below_min(params):
    with pytest.raises(ValidationError) as exc_info:
        EventListReq(**params)
    assert error_types(exc_info) == ["greater_than_equal"]


def test_list_req_sgg_code_without_sd_code():
    with pytest.raises(ValidationError) as exc_info:
        EventListReq(sgg_code="110")
    assert error_types(exc_info) == ["REQ_INVALID_PARAM"]


def test_list_req_region_filter():
    req = EventListReq(sd_code="11", sgg_code="110", status="ONGOING")
    assert req.status == EventStatus.ONGOING


def test_list_req_from_date_after_to_date():
    with pytest.raises(ValidationError) as exc_info:
        EventListReq(from_date="2026-05-03", to_date="2026-05-01")
    assert error_types(exc_info) == ["REQ_INVALID_PARAM"]


def test_list_req_same_from_and_to_date():
    req = EventListReq(from_date="2026-05-01", to_date="2026-05-01")
    assert req.from_date == req.to_date


# ---- EventCreateReq ----

def test_create_req_valid():
    req = EventCreateReq(
        **VALID_CREATE,
        info={"eventplace": "  광화문 광장  "},
        image_urls=["https://img/1.jpg", "https://img/2.jpg"],
        poster_url="https://img/2.jpg",
    )

    assert req.start_date == date(2026, 5, 1)
    assert req.info.eventplace == "광화문 광장"     # 앞뒤 공백 제거
    assert req.addr1 is None


def test_create_req_defaults():
    req = EventCreateReq(**VALID_CREATE)
    assert (req.info, req.image_urls, req.poster_url) == (None, [], None)


def test_create_req_same_start_and_end_date():
    req = EventCreateReq(**{**VALID_CREATE, "end_date": "2026-05-01"})
    assert req.start_date == req.end_date


@pytest.mark.parametrize(
    "overrides",
    [
        {"end_date": "2026-04-30"},                                   # 기간 역전
        {"image_urls": ["https://img/1.jpg", "https://img/1.jpg"]},  # URL 중복
        {"poster_url": "https://img/9.jpg"},                          # 목록에 없는 포스터
    ],
)
def test_create_req_invalid_param(overrides):
    with pytest.raises(ValidationError) as exc_info:
        EventCreateReq(**{**VALID_CREATE, **overrides})
    assert error_types(exc_info) == ["REQ_INVALID_PARAM"]


@pytest.mark.parametrize("field", ["title", "lDongRegnCd", "lDongSignguCd"])
def test_create_req_blank_required_field(field):
    with pytest.raises(ValidationError) as exc_info:
        EventCreateReq(**{**VALID_CREATE, field: "   "})
    assert error_types(exc_info) == ["string_too_short"]


def test_create_req_missing_required_field():
    body = {k: v for k, v in VALID_CREATE.items() if k != "title"}
    with pytest.raises(ValidationError) as exc_info:
        EventCreateReq(**body)
    assert error_types(exc_info) == ["missing"]


@pytest.mark.parametrize(
    "overrides",
    [{"approval_status": "APPROVED"}, {"info": {"unknown": "x"}}],
)
def test_create_req_extra_field_forbidden(overrides):
    with pytest.raises(ValidationError) as exc_info:
        EventCreateReq(**{**VALID_CREATE, **overrides})
    assert error_types(exc_info) == ["extra_forbidden"]
