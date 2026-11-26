# =====================================================================================
# festa_box/tourapi/mapper.py
# TourAPI 응답 객체를 DB 모델(또는 모델에 넣을 필드 dict)로 변환
# YYYYMMDD → date, YYYYMMDDHHMMSS → datetime(KST), imgname의 "포스터" → is_poster
#
# services/sync_service.py에서 사용
# =====================================================================================

from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from festa_box.core.error_codes import ErrorCode
from festa_box.core.errors import AppError
from festa_box.models import Event, EventImage, Region
from festa_box.models.enums import ApprovalStatus, EventSource
from festa_box.tourapi.schemas import FestivalItem, ImageItem, IntroItem, LdongItem

# TourAPI 시각(modifiedtime)의 기준 시간대
KST = ZoneInfo("Asia/Seoul")

# imgname에 이 문자열이 있으면 포스터 이미지
POSTER_KEYWORD = "포스터"


def item_error(code: ErrorCode, content_id: str, message: str) -> AppError:
    """
    (code, content_id, message) -> AppError
    항목 하나의 변환 실패 (sync_service가 해당 항목만 스킵하고 로그)
    """
    return AppError(
        code, f"{message} (contentid={content_id})", detail={"contentid": content_id}
    )


def parse_date(value: str, content_id: str) -> date:
    """
    (value, content_id) -> date
    YYYYMMDD → date, 없는 날짜(예: 20260230)면 TOUR_ITEM_INVALID
    """
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError as e:
        raise item_error(
            ErrorCode.TOUR_ITEM_INVALID, content_id, f"날짜 형식 오류: {value}"
        ) from e


def parse_datetime(value: str, content_id: str) -> datetime:
    """
    (value, content_id) -> datetime
    YYYYMMDDHHMMSS → KST datetime, 형식 오류면 TOUR_ITEM_INVALID
    """
    try:
        return datetime.strptime(value, "%Y%m%d%H%M%S").replace(tzinfo=KST)
    except ValueError as e:
        raise item_error(
            ErrorCode.TOUR_ITEM_INVALID, content_id, f"시각 형식 오류: {value}"
        ) from e


def to_region(item: LdongItem) -> Region:
    """
    (item) -> Region
    ldongCode2 항목 → Region
    """
    return Region(
        sd_code=item.lDongRegnCd,
        sd_name=item.lDongRegnNm,
        sgg_code=item.lDongSignguCd,
        sgg_name=item.lDongSignguNm,
    )


def festival_fields(item: FestivalItem) -> dict[str, Any]:
    """
    (item) -> dict
    searchFestival2 항목 → Event 내용 필드 (TourAPI 우선 덮어쓰기 대상만)
    승인 상태 등 서버가 관리하는 값은 포함하지 않음
    종료일이 시작일보다 빠르면 TOUR_ITEM_DATE_RANGE
    """
    start_date = parse_date(item.eventstartdate, item.contentid)
    end_date = parse_date(item.eventenddate, item.contentid)
    if end_date < start_date:
        raise item_error(
            ErrorCode.TOUR_ITEM_DATE_RANGE,
            item.contentid,
            f"종료일이 시작일보다 빠릅니다: {item.eventstartdate} ~ {item.eventenddate}",
        )

    return {
        "title": item.title,
        "start_date": start_date,
        "end_date": end_date,
        "addr1": item.addr1,
        "addr2": item.addr2,
        "lDongRegnCd": item.lDongRegnCd,
        "lDongSignguCd": item.lDongSignguCd,
        "modified_time": parse_datetime(item.modifiedtime, item.contentid),
    }


def to_event(item: FestivalItem) -> Event:
    """
    (item) -> Event
    searchFestival2 항목 → 새 Event (source = TOURAPI, 바로 client에 노출되는 APPROVED)
    """
    return Event(
        content_id=item.contentid,
        source=EventSource.TOURAPI,
        approval_status=ApprovalStatus.APPROVED,
        **festival_fields(item),
    )


def intro_fields(item: IntroItem) -> dict[str, Any]:
    """
    (item) -> dict
    detailIntro2 항목 → EventInfo 필드 (contentid 제외)
    """
    return item.model_dump(exclude={"contentid"})


def to_event_image(item: ImageItem, sort_order: int = 0) -> EventImage:
    """
    (item, sort_order) -> EventImage
    detailImage2 항목 → EventImage, imgname에 "포스터"가 있으면 is_poster = True
    sort_order는 응답 안에서의 순서 (0부터)
    """
    return EventImage(
        image_url=item.originimgurl,
        is_poster=POSTER_KEYWORD in (item.imgname or ""),
        sort_order=sort_order,
    )
