# =====================================================================================
# tests/tourapi/test_tourapi_mapper.py
# tourapi/mapper.py 테스트 (TourAPI 응답 객체 → DB 모델 변환)
#
# fixture_items fixture는 tests/tourapi/conftest.py에 정의 (저장한 실제 응답 사용)
# =====================================================================================

from datetime import date, datetime

import pytest

from festa_box.core.error_codes import ErrorCode
from festa_box.core.errors import AppError
from festa_box.models.enums import ApprovalStatus, EventSource
from festa_box.tourapi.mapper import (
    KST,
    festival_fields,
    intro_fields,
    to_event,
    to_event_image,
    to_region,
)
from festa_box.tourapi.schemas import FestivalItem, ImageItem, IntroItem, LdongItem


@pytest.fixture
def festival(fixture_items) -> FestivalItem:
    """
    (fixture_items) -> FestivalItem
    저장한 searchFestival2 응답의 첫 항목
    """
    return FestivalItem.model_validate(fixture_items("search_festival")[0])


def test_to_region(fixture_items):
    region = to_region(LdongItem.model_validate(fixture_items("ldong_code")[0]))

    assert (region.sd_code, region.sd_name) == ("11", "서울특별시")
    assert (region.sgg_code, region.sgg_name) == ("110", "종로구")


def test_festival_fields(festival):
    fields = festival_fields(festival)

    assert fields["title"] == festival.title
    start = datetime.strptime(festival.eventstartdate, "%Y%m%d").date()
    assert fields["start_date"] == start
    assert fields["end_date"] >= fields["start_date"]
    assert fields["modified_time"].tzinfo == KST
    assert fields["lDongRegnCd"] == festival.lDongRegnCd
    # 서버가 관리하는 값은 덮어쓰지 않도록 포함하지 않음
    server_fields = {"approval_status", "reject_reason", "reviewed_at", "source"}
    assert not server_fields & set(fields)


def test_festival_fields_converts_dates(festival):
    item = festival.model_copy(
        update={
            "eventstartdate": "20260501",
            "eventenddate": "20260503",
            "modifiedtime": "20260410153045",
        }
    )
    fields = festival_fields(item)

    assert fields["start_date"] == date(2026, 5, 1)
    assert fields["end_date"] == date(2026, 5, 3)
    assert fields["modified_time"] == datetime(2026, 4, 10, 15, 30, 45, tzinfo=KST)


def test_festival_same_start_and_end(festival):
    item = festival.model_copy(
        update={"eventstartdate": "20260501", "eventenddate": "20260501"}
    )
    fields = festival_fields(item)
    assert fields["start_date"] == fields["end_date"]


def test_festival_date_range_error(festival):
    item = festival.model_copy(
        update={"eventstartdate": "20260503", "eventenddate": "20260501"}
    )

    with pytest.raises(AppError) as exc_info:
        festival_fields(item)
    assert exc_info.value.error_code == ErrorCode.TOUR_ITEM_DATE_RANGE
    assert exc_info.value.detail == {"contentid": festival.contentid}


@pytest.mark.parametrize(
    "update",
    [
        {"eventstartdate": "20260230"},     # 없는 날짜
        {"eventenddate": "20261301"},       # 없는 월
        {"modifiedtime": "20260410256000"},  # 없는 시각
    ],
)
def test_festival_invalid_date(festival, update):
    with pytest.raises(AppError) as exc_info:
        festival_fields(festival.model_copy(update=update))
    assert exc_info.value.error_code == ErrorCode.TOUR_ITEM_INVALID


def test_to_event(festival):
    event = to_event(festival)

    assert event.content_id == festival.contentid
    assert event.source == EventSource.TOURAPI
    assert event.approval_status == ApprovalStatus.APPROVED
    assert event.title == festival.title


def test_intro_fields(fixture_items):
    intro = IntroItem.model_validate(fixture_items("detail_intro")[0])

    fields = intro_fields(intro)

    assert "contentid" not in fields
    assert fields["sponsor1"] == intro.sponsor1
    assert set(fields) == set(IntroItem.model_fields) - {"contentid"}


@pytest.mark.parametrize(
    ("imgname", "is_poster"),
    [("행사 포스터 (2).jpg", True), ("포스터", True), ("행사 사진.jpg", False), (None, False)],
)
def test_to_event_image(imgname, is_poster):
    item = ImageItem(contentid="1", originimgurl="https://img/1.jpg", imgname=imgname)

    image = to_event_image(item)

    assert image.image_url == "https://img/1.jpg"
    assert image.is_poster is is_poster


def test_to_event_image_fixture(fixture_items):
    # 저장한 응답의 이미지 이름에 "포스터"가 들어 있음
    raw = fixture_items("detail_image")[0]
    image = to_event_image(ImageItem.model_validate(raw))

    assert image.is_poster is ("포스터" in raw["imgname"])
