# =====================================================================================
# tests/schemas/conftest.py
# 스키마 테스트용 모델 객체 fixture (DB에 저장하지 않은 상태로 사용)
#
# tests/schemas/의 테스트 파일에서 사용
# =====================================================================================

import uuid
from datetime import date, datetime

import pytest

from festa_box.models import Event, EventImage, EventInfo, Region
from festa_box.models.enums import ApprovalStatus, EventSource
from festa_box.schemas.event import KST

@pytest.fixture
def today() -> date:
    """
    () -> date
    응답 변환 테스트의 기준 날짜, event 기간(05-01 ~ 05-03) 안이라 ONGOING
    """
    return date(2026, 5, 2)


@pytest.fixture
def region() -> Region:
    return Region(sd_code="11", sd_name="서울특별시", sgg_code="110", sgg_name="종로구")


@pytest.fixture
def event(region) -> Event:
    """
    (region) -> Event
    상세 정보와 이미지 2장(포스터 1장)을 가진 승인된 TOURAPI 이벤트
    """
    event = Event(
        event_id=uuid.uuid4(),
        content_id="1000",
        source=EventSource.TOURAPI,
        approval_status=ApprovalStatus.APPROVED,
        title="테스트 축제",
        start_date=date(2026, 5, 1),
        end_date=date(2026, 5, 3),
        addr1="서울 종로구",
        lDongRegnCd=region.sd_code,
        lDongSignguCd=region.sgg_code,
        created_at=datetime(2026, 4, 1, 9, 0, tzinfo=KST),
        updated_at=datetime(2026, 4, 2, 9, 0, tzinfo=KST),
    )
    event.region = region
    event.info = EventInfo(eventplace="광화문 광장")
    # DB에 저장하지 않으므로 기본값(is_poster=False)도 직접 지정
    images = [("https://img/1.jpg", False), ("https://img/2.jpg", True)]
    event.images = [
        EventImage(image_id=uuid.uuid4(), image_url=url, is_poster=is_poster)
        for url, is_poster in images
    ]
    return event
