# =====================================================================================
# festa_box/api/routes/admin.py
# 어드민 API (승인 대기 목록, 상세, 이벤트 수정, 승인/거절)
# 모든 경로에 core/auth.py의 require_admin 적용 (X-Admin-Password 헤더 필요)
#
# main.py에서 등록
# =====================================================================================

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from festa_box.api.deps import DbSession, Today
from festa_box.core.auth import require_admin
from festa_box.schemas.admin import (
    AdminEventDetailRes,
    AdminEventListReq,
    AdminEventListRes,
    EventApprovalReq,
    EventApprovalRes,
    EventUpdateReq,
)
from festa_box.schemas.error import ErrorRes
from festa_box.services import admin_service

router = APIRouter(
    prefix="/api/admin/events",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
    responses={401: {"model": ErrorRes, "description": "ADMIN_UNAUTHORIZED"}},
)

# /docs에 표시할 에러 응답 형식
INVALID_PARAM = {400: {"model": ErrorRes, "description": "REQ_INVALID_PARAM"}}
NOT_FOUND = {404: {"model": ErrorRes, "description": "EVENT_NOT_FOUND"}}
APPROVAL_ERRORS = {
    400: {"model": ErrorRes, "description": "REJECT_REASON_REQUIRED"},
    409: {"model": ErrorRes, "description": "EVENT_INVALID_STATUS_TRANSITION"},
}


@router.get(
    "",
    response_model=AdminEventListRes,
    responses=INVALID_PARAM,
    summary="승인 대기 이벤트 목록 조회",
)
def list_events(
    params: Annotated[AdminEventListReq, Query()], db: DbSession, today: Today
) -> AdminEventListRes:
    """
    승인 상태(기본 PENDING)와 출처로 이벤트 목록 조회, 먼저 들어온 순
    """
    return admin_service.list_events(db, params, today)


@router.get(
    "/{event_id}",
    response_model=AdminEventDetailRes,
    responses=NOT_FOUND,
    summary="이벤트 상세 조회 (승인 전 포함)",
)
def get_event(event_id: uuid.UUID, db: DbSession, today: Today) -> AdminEventDetailRes:
    """
    승인 여부를 판단할 수 있도록 승인 상태와 관계없이 상세 정보 조회
    """
    return admin_service.get_event(db, event_id, today)


@router.patch(
    "/{event_id}",
    response_model=AdminEventDetailRes,
    responses={**INVALID_PARAM, **NOT_FOUND},
    summary="이벤트 수정 (보낸 필드만)",
)
def update_event(
    event_id: uuid.UUID, req: EventUpdateReq, db: DbSession, today: Today
) -> AdminEventDetailRes:
    """
    내용만 수정, 승인 상태는 승인/거절 API에서만 변경
    TourAPI 이벤트는 다음 동기화 때 TourAPI 값으로 덮어써질 수 있음
    """
    return admin_service.update_event(db, event_id, req, today)


@router.patch(
    "/{event_id}/approval",
    response_model=EventApprovalRes,
    responses={**APPROVAL_ERRORS, **NOT_FOUND},
    summary="이벤트 승인/거절",
)
def change_approval(
    event_id: uuid.UUID, req: EventApprovalReq, db: DbSession
) -> EventApprovalRes:
    """
    PENDING → APPROVED/REJECTED, APPROVED → REJECTED, REJECTED → APPROVED만 가능
    거절할 때는 reject_reason 필수
    """
    return admin_service.change_approval(db, event_id, req)
