# =====================================================================================
# festa_box/api/routes/events.py
# 이벤트 목록 조회, 상세 조회, 추가 요청 API (client용, 승인된 이벤트만 노출)
#
# main.py에서 등록
# =====================================================================================

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from festa_box.api.deps import DbSession, Today
from festa_box.schemas.error import ErrorRes
from festa_box.schemas.event import (
    EventCreateReq,
    EventCreateRes,
    EventDetailRes,
    EventListReq,
    EventListRes,
)
from festa_box.services import event_service

router = APIRouter(prefix="/api/events", tags=["events"])

# /docs에 표시할 에러 응답 형식
INVALID_PARAM = {400: {"model": ErrorRes, "description": "REQ_INVALID_PARAM"}}
NOT_FOUND = {404: {"model": ErrorRes, "description": "EVENT_NOT_FOUND"}}
DUPLICATE = {409: {"model": ErrorRes, "description": "EVENT_REQUEST_DUPLICATE"}}


@router.get(
    "",
    response_model=EventListRes,
    responses=INVALID_PARAM,
    summary="이벤트 목록 조회",
)
def list_events(
    params: Annotated[EventListReq, Query()], db: DbSession, today: Today
) -> EventListRes:
    """
    승인된 이벤트를 지역/진행 상태/기간으로 필터링해 페이지 단위로 조회
    """
    return event_service.list_events(db, params, today)


@router.get(
    "/{event_id}",
    response_model=EventDetailRes,
    responses=NOT_FOUND,
    summary="이벤트 상세 조회",
)
def get_event(event_id: uuid.UUID, db: DbSession, today: Today) -> EventDetailRes:
    """
    이벤트 하나의 기본 정보, 상세 정보, 이미지 목록
    """
    return event_service.get_event(db, event_id, today)


@router.post(
    "",
    response_model=EventCreateRes,
    status_code=status.HTTP_201_CREATED,
    responses={**INVALID_PARAM, **DUPLICATE},
    summary="이벤트 추가 요청",
)
def create_event(req: EventCreateReq, db: DbSession) -> EventCreateRes:
    """
    새 이벤트 추가 요청, 어드민이 승인하기 전까지는 목록/상세에 나오지 않음
    """
    return event_service.create_event(db, req)
