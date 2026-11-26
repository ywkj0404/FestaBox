# =====================================================================================
# festa_box/repositories/event_repo.py
# Event, EventInfo, EventImage 테이블 쿼리
# 목록(필터/페이지네이션)/상세 조회, 추가, 수정, contentid 기준 조회, 이미지 교체
#
# services/event_service.py, services/admin_service.py, services/sync_service.py에서 사용
# =====================================================================================

import uuid
from datetime import date
from typing import Any

from sqlalchemy import Select, delete, exists, func, select
from sqlalchemy.orm import Session, selectinload

from festa_box.models import Event, EventImage, EventInfo
from festa_box.models.enums import ApprovalStatus, EventSource

# 응답 변환에 필요한 관계를 한 번에 불러오는 옵션 (이벤트마다 추가 쿼리 방지)
WITH_REGION_AND_IMAGES = (selectinload(Event.region), selectinload(Event.images))

# 목록 정렬 방식별 ORDER BY (같은 값이면 다음 컬럼, 마지막은 event_id로 순서 고정)
# 키는 schemas.event.EventSort 값, None은 기본순
LIST_ORDERS = {
    None: (Event.start_date, Event.title, Event.event_id),
    "date_asc": (Event.start_date, Event.title, Event.event_id),
    "date_desc": (Event.start_date.desc(), Event.title, Event.event_id),
    "title_asc": (Event.title, Event.start_date, Event.event_id),
    "title_desc": (Event.title.desc(), Event.start_date, Event.event_id),
}


def list_events(
    db: Session,
    *,
    approval_status: ApprovalStatus,
    sd_code: str | None = None,
    sgg_code: str | None = None,
    start_from: date | None = None,
    start_to: date | None = None,
    end_from: date | None = None,
    end_to: date | None = None,
    sort: str | None = None,
    offset: int = 0,
    limit: int = 20,
) -> tuple[list[Event], int]:
    """
    (db, approval_status, 필터, sort, offset, limit) -> (이벤트 목록, 전체 건수)
    날짜 조건은 모두 경계 포함 (start_from <= start_date <= start_to 등)
    sort에 맞춰 정렬 (LIST_ORDERS), 지역과 이미지를 함께 불러옴
    """
    conditions = [Event.approval_status == approval_status]
    if sd_code is not None:
        conditions.append(Event.lDongRegnCd == sd_code)
    if sgg_code is not None:
        conditions.append(Event.lDongSignguCd == sgg_code)
    if start_from is not None:
        conditions.append(Event.start_date >= start_from)
    if start_to is not None:
        conditions.append(Event.start_date <= start_to)
    if end_from is not None:
        conditions.append(Event.end_date >= end_from)
    if end_to is not None:
        conditions.append(Event.end_date <= end_to)

    total = db.scalar(select(func.count()).select_from(Event).where(*conditions))
    query: Select = (
        select(Event)
        .where(*conditions)
        .options(*WITH_REGION_AND_IMAGES)
        .order_by(*LIST_ORDERS[sort])
        .offset(offset)
        .limit(limit)
    )
    return list(db.scalars(query)), total or 0


def list_for_admin(
    db: Session,
    *,
    approval_status: ApprovalStatus,
    source: EventSource | None = None,
    offset: int = 0,
    limit: int = 20,
) -> tuple[list[Event], int]:
    """
    (db, approval_status, source, offset, limit) -> (이벤트 목록, 전체 건수)
    승인 상태(와 출처)로 조회, 먼저 들어온 이벤트부터 (created_at 순)
    """
    conditions = [Event.approval_status == approval_status]
    if source is not None:
        conditions.append(Event.source == source)

    total = db.scalar(select(func.count()).select_from(Event).where(*conditions))
    query = (
        select(Event)
        .where(*conditions)
        .options(*WITH_REGION_AND_IMAGES)
        .order_by(Event.created_at, Event.event_id)
        .offset(offset)
        .limit(limit)
    )
    return list(db.scalars(query)), total or 0


def get_detail(db: Session, event_id: uuid.UUID) -> Event | None:
    """
    (db, event_id) -> Event | None
    이벤트 하나를 지역, 이미지, 상세 정보와 함께 조회
    """
    query = (
        select(Event)
        .where(Event.event_id == event_id)
        .options(*WITH_REGION_AND_IMAGES, selectinload(Event.info))
    )
    return db.scalar(query)


def find_duplicate(
    db: Session,
    *,
    title: str,
    start_date: date,
    sd_code: str,
    sgg_code: str,
    exclude_statuses: tuple[ApprovalStatus, ...] = (),
) -> Event | None:
    """
    (db, title, start_date, sd_code, sgg_code, exclude_statuses) -> Event | None
    제목(대소문자/앞뒤 공백 무시), 시작일, 지역이 같은 이벤트 하나 조회
    exclude_statuses에 있는 승인 상태의 이벤트는 제외
    """
    conditions = [
        func.lower(func.trim(Event.title)) == title.strip().lower(),
        Event.start_date == start_date,
        Event.lDongRegnCd == sd_code,
        Event.lDongSignguCd == sgg_code,
    ]
    if exclude_statuses:
        conditions.append(Event.approval_status.not_in(exclude_statuses))
    return db.scalar(select(Event).where(*conditions).limit(1))


def has_any(db: Session) -> bool:
    """
    (db) -> bool
    이벤트가 하나라도 있는지 (INITIAL 동기화 필요 여부 판단)
    """
    return bool(db.scalar(select(exists().select_from(Event))))


def get_by_content_id(db: Session, content_id: str) -> Event | None:
    """
    (db, content_id) -> Event | None
    TourAPI contentid로 이벤트 조회
    """
    return db.scalar(select(Event).where(Event.content_id == content_id))


def get_by_content_ids(db: Session, content_ids: list[str]) -> dict[str, Event]:
    """
    (db, content_ids) -> {content_id: Event}
    여러 contentid의 이벤트를 한 번에 조회 (없는 contentid는 결과에 없음)
    """
    if not content_ids:
        return {}
    events = db.scalars(select(Event).where(Event.content_id.in_(content_ids)))
    return {event.content_id: event for event in events}


def add(db: Session, event: Event) -> Event:
    """
    (db, event) -> Event
    이벤트 추가 후 flush (event_id, created_at 확정)
    """
    db.add(event)
    db.flush()
    return event


def update_fields(db: Session, event: Event, fields: dict[str, Any]) -> Event:
    """
    (db, event, fields) -> Event
    fields에 있는 컬럼만 수정 후 flush
    """
    for name, value in fields.items():
        setattr(event, name, value)
    db.flush()
    return event


def upsert_info(db: Session, event_id: uuid.UUID, fields: dict[str, Any]) -> EventInfo:
    """
    (db, event_id, fields) -> EventInfo
    이벤트 상세 정보가 있으면 덮어쓰고 없으면 추가
    """
    info = db.get(EventInfo, event_id)
    if info is None:
        info = EventInfo(event_id=event_id)
        db.add(info)
    for name, value in fields.items():
        setattr(info, name, value)
    db.flush()
    return info


def delete_info(db: Session, event_id: uuid.UUID) -> None:
    """
    (db, event_id) -> None
    이벤트 상세 정보 삭제 (없으면 아무것도 안 함)
    """
    info = db.get(EventInfo, event_id)
    if info is not None:
        db.delete(info)
        db.flush()
    event = db.get(Event, event_id)
    if event is not None:
        db.expire(event, ["info"])


def replace_images(
    db: Session, event_id: uuid.UUID, images: list[EventImage]
) -> list[EventImage]:
    """
    (db, event_id, images) -> list[EventImage]
    이벤트의 이미지를 모두 지우고 새 목록으로 교체
    """
    db.execute(delete(EventImage).where(EventImage.event_id == event_id))
    for image in images:
        image.event_id = event_id
        db.add(image)
    db.flush()
    # 이미 메모리에 올라온 Event.images가 있으면 지운 이미지가 남지 않도록 갱신
    event = db.get(Event, event_id)
    if event is not None:
        db.expire(event, ["images"])
    return images
