# =====================================================================================
# festa_box/services/event_service.py
# client용 지역/이벤트 조회와 이벤트 추가 요청 처리
# - client에는 approval_status = APPROVED인 이벤트만 보여줌
# - 진행 상태(EventStatus)는 KST 오늘 날짜 기준으로 계산
# - 추가 요청은 source = USER, approval_status = PENDING으로 저장 (어드민 승인 후 노출)
#
# api/routes/regions.py, api/routes/events.py에서 사용
# =====================================================================================

import uuid
from datetime import date, timedelta

from sqlalchemy.orm import Session

from festa_box.core.error_codes import ErrorCode
from festa_box.core.errors import AppError
from festa_box.models import Event, EventImage, EventInfo
from festa_box.models.enums import ApprovalStatus, EventSource
from festa_box.repositories import event_repo, region_repo
from festa_box.schemas.event import (
    EventCreateReq,
    EventCreateRes,
    EventDetailRes,
    EventListReq,
    EventListRes,
    EventRes,
    EventStatus,
    RegionEventListReq,
)
from festa_box.schemas.region import RegionListRes, RegionRes

# 중복 요청 검사에서 제외할 승인 상태 (거절된 이벤트는 다시 요청할 수 있음)
DUPLICATE_IGNORED_STATUSES = (ApprovalStatus.REJECTED,)

# EventCreateReq 중 Event 컬럼에 바로 들어가는 필드 (info, 이미지는 따로 처리)
CREATE_EVENT_FIELDS = {
    "title", "start_date", "end_date", "lDongRegnCd", "lDongSignguCd", "addr1", "addr2"
}


def list_regions(db: Session) -> RegionListRes:
    """
    (db) -> RegionListRes
    지역 전체 목록
    """
    items = [RegionRes.model_validate(r) for r in region_repo.list_all(db)]
    return RegionListRes(items=items)


def status_date_filters(
    status: EventStatus | None, today: date
) -> dict[str, date | None]:
    """
    (status, today) -> {start_from, start_to, end_from, end_to}
    진행 상태를 시작일/종료일 조건으로 변환 (경계 포함)
    UPCOMING: today < start_date, ONGOING: start_date <= today <= end_date,
    ENDED: end_date < today
    """
    filters: dict[str, date | None] = {
        "start_from": None, "start_to": None, "end_from": None, "end_to": None
    }
    if status == EventStatus.UPCOMING:
        filters["start_from"] = today + timedelta(days=1)
    elif status == EventStatus.ONGOING:
        filters["start_to"] = today
        filters["end_from"] = today
    elif status == EventStatus.ENDED:
        filters["end_to"] = today - timedelta(days=1)
    return filters


def merge_period(
    filters: dict[str, date | None],
    from_date: date | None,
    to_date: date | None,
) -> dict[str, date | None]:
    """
    (filters, from_date, to_date) -> filters
    조회 기간(from_date ~ to_date)과 겹치는 이벤트 조건을 진행 상태 조건에 합침
    기간이 겹치려면 end_date >= from_date 이고 start_date <= to_date
    """
    if from_date is not None:
        current = filters["end_from"]
        filters["end_from"] = max(current, from_date) if current else from_date
    if to_date is not None:
        current = filters["start_to"]
        filters["start_to"] = min(current, to_date) if current else to_date
    return filters


def merge_hide_ended(
    filters: dict[str, date | None], hide_ended: bool, today: date
) -> dict[str, date | None]:
    """
    (filters, hide_ended, today) -> filters
    hide_ended면 오늘 이후 종료되는 이벤트만 남김 (end_date >= today)
    조회 기간과 함께 쓰면 from_date와 today 중 늦은 날짜가 기준
    """
    if hide_ended:
        current = filters["end_from"]
        filters["end_from"] = max(current, today) if current else today
    return filters


def check_region_filter(db: Session, sd_code: str | None, sgg_code: str | None) -> None:
    """
    (db, sd_code, sgg_code) -> None
    목록 필터의 지역 코드가 없으면 REQ_INVALID_PARAM
    """
    if sd_code is None:
        return
    found = (
        region_repo.exists_code(db, sd_code, sgg_code) if sgg_code is not None
        else region_repo.exists_sd_code(db, sd_code)
    )
    if not found:
        raise AppError(
            ErrorCode.REQ_INVALID_PARAM,
            "없는 지역 코드입니다",
            detail={"sd_code": sd_code, "sgg_code": sgg_code},
        )


def list_events(db: Session, req: EventListReq, today: date) -> EventListRes:
    """
    (db, req, today) -> EventListRes
    APPROVED 이벤트를 지역/진행 상태/기간/지난 행사 여부로 필터링하고
    sort 순서로 페이지 단위 조회
    """
    check_region_filter(db, req.sd_code, req.sgg_code)
    filters = merge_period(
        status_date_filters(req.status, today), req.from_date, req.to_date
    )
    filters = merge_hide_ended(filters, req.hide_ended, today)

    events, total = event_repo.list_events(
        db,
        approval_status=ApprovalStatus.APPROVED,
        sd_code=req.sd_code,
        sgg_code=req.sgg_code,
        sort=req.sort,
        offset=(req.page - 1) * req.size,
        limit=req.size,
        **filters,
    )
    return EventListRes(
        items=[EventRes.from_model(event, today) for event in events],
        page=req.page,
        size=req.size,
        total_count=total,
    )


def list_region_events(
    db: Session, sd_code: str, req: RegionEventListReq, today: date
) -> EventListRes:
    """
    (db, sd_code, req, today) -> EventListRes
    지역별 APPROVED 이벤트 목록, sgg_code가 없으면 시도 전체, 있으면 해당 시군구만
    경로로 지정한 지역이 없으면 REGION_NOT_FOUND(404)
    """
    found = (
        region_repo.exists_code(db, sd_code, req.sgg_code) if req.sgg_code is not None
        else region_repo.exists_sd_code(db, sd_code)
    )
    if not found:
        raise AppError(
            ErrorCode.REGION_NOT_FOUND,
            detail={"sd_code": sd_code, "sgg_code": req.sgg_code},
        )

    list_req = EventListReq(sd_code=sd_code, **req.model_dump())
    return list_events(db, list_req, today)


def get_event(db: Session, event_id: uuid.UUID, today: date) -> EventDetailRes:
    """
    (db, event_id, today) -> EventDetailRes
    이벤트 상세 조회, 없거나 승인되지 않은 이벤트면 EVENT_NOT_FOUND
    (PENDING/REJECTED 이벤트가 있다는 사실도 client에 드러내지 않음)
    """
    event = event_repo.get_detail(db, event_id)
    if event is None or event.approval_status != ApprovalStatus.APPROVED:
        raise AppError(ErrorCode.EVENT_NOT_FOUND, detail={"event_id": str(event_id)})
    return EventDetailRes.from_model(event, today)


def create_event(db: Session, req: EventCreateReq) -> EventCreateRes:
    """
    (db, req) -> EventCreateRes
    client의 이벤트 추가 요청을 PENDING으로 저장
    지역 코드가 없으면 REQ_INVALID_PARAM,
    제목/시작일/지역이 같은 이벤트가 이미 있거나 요청돼 있으면 EVENT_REQUEST_DUPLICATE
    """
    if not region_repo.exists_code(db, req.lDongRegnCd, req.lDongSignguCd):
        raise AppError(
            ErrorCode.REQ_INVALID_PARAM,
            "없는 지역 코드입니다",
            detail={"lDongRegnCd": req.lDongRegnCd, "lDongSignguCd": req.lDongSignguCd},
        )

    duplicate = event_repo.find_duplicate(
        db,
        title=req.title,
        start_date=req.start_date,
        sd_code=req.lDongRegnCd,
        sgg_code=req.lDongSignguCd,
        exclude_statuses=DUPLICATE_IGNORED_STATUSES,
    )
    if duplicate is not None:
        raise AppError(ErrorCode.EVENT_REQUEST_DUPLICATE)

    event = Event(
        source=EventSource.USER,
        approval_status=ApprovalStatus.PENDING,
        **req.model_dump(include=CREATE_EVENT_FIELDS),
    )
    if req.info is not None:
        event.info = EventInfo(**req.info.model_dump())
    event.images = [
        EventImage(image_url=url, is_poster=url == req.poster_url, sort_order=order)
        for order, url in enumerate(req.image_urls)
    ]
    event_repo.add(db, event)
    db.commit()

    return EventCreateRes(
        event_id=event.event_id, approval_status=event.approval_status
    )
