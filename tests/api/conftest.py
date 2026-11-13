# =====================================================================================
# tests/api/conftest.py
# API 테스트 공용 fixture (오늘 날짜 고정, 지역/이벤트 미리 저장)
#
# client, db_session fixture는 tests/conftest.py에 정의
# =====================================================================================

from datetime import date

import pytest

from festa_box.api.deps import get_today
from festa_box.main import app
from festa_box.models import Event, EventImage, EventInfo, Region
from festa_box.models.enums import ApprovalStatus, EventSource

# 진행 상태 계산 기준 날짜
TODAY = date(2026, 5, 10)


@pytest.fixture(autouse=True)
def fixed_today():
    """
    API의 오늘 날짜를 TODAY로 고정 (테스트가 끝나면 원래대로)
    """
    app.dependency_overrides[get_today] = lambda: TODAY
    yield
    app.dependency_overrides.pop(get_today, None)


@pytest.fixture
def regions(db_session) -> list[Region]:
    """
    (db_session) -> list[Region]
    서울 종로구(11-110), 서울 중구(11-140), 부산 동래구(26-260)
    """
    regions = [
        Region(sd_code="11", sd_name="서울특별시", sgg_code="110", sgg_name="종로구"),
        Region(sd_code="11", sd_name="서울특별시", sgg_code="140", sgg_name="중구"),
        Region(sd_code="26", sd_name="부산광역시", sgg_code="260", sgg_name="동래구"),
    ]
    db_session.add_all(regions)
    db_session.commit()
    return regions


def make_event(
    title: str,
    start: date,
    end: date,
    region: tuple[str, str] = ("11", "110"),
    status: ApprovalStatus = ApprovalStatus.APPROVED,
) -> Event:
    """
    (title, start, end, region, status) -> Event
    TOURAPI 이벤트 (지역 기본값은 종로구)
    """
    return Event(
        content_id=title,
        source=EventSource.TOURAPI,
        approval_status=status,
        title=title,
        start_date=start,
        end_date=end,
        addr1=f"{title} 주소",
        lDongRegnCd=region[0],
        lDongSignguCd=region[1],
    )


@pytest.fixture
def events(db_session, regions) -> dict[str, Event]:
    """
    (db_session, regions) -> {title: Event}
    TODAY(05-10) 기준
    - ended:    부산 동래구, 05-01 ~ 05-02 (APPROVED)
    - ongoing:  종로구, 05-09 ~ 05-11 (APPROVED, 상세 정보와 포스터 이미지 있음)
    - upcoming: 중구, 05-20 ~ 05-21 (APPROVED)
    - pending, rejected: 종로구, 05-09 ~ 05-11 (client에는 안 보여야 함)
    """
    ongoing = make_event("ongoing", date(2026, 5, 9), date(2026, 5, 11))
    ongoing.info = EventInfo(eventplace="광장", playtime="10:00~18:00")
    ongoing.images = [
        EventImage(image_url="https://img/photo.jpg", is_poster=False),
        EventImage(image_url="https://img/poster.jpg", is_poster=True),
    ]
    events = [
        make_event("ended", date(2026, 5, 1), date(2026, 5, 2), ("26", "260")),
        ongoing,
        make_event("upcoming", date(2026, 5, 20), date(2026, 5, 21), ("11", "140")),
        make_event(
            "pending", date(2026, 5, 9), date(2026, 5, 11),
            status=ApprovalStatus.PENDING,
        ),
        make_event(
            "rejected", date(2026, 5, 9), date(2026, 5, 11),
            status=ApprovalStatus.REJECTED,
        ),
    ]
    db_session.add_all(events)
    db_session.commit()
    return {event.title: event for event in events}
