# =====================================================================================
# festa_box/services/admin_service.py
# 어드민용 이벤트 관리 (승인 대기 목록, 상세, 내용 수정, 승인/거절)
# - 내용 수정과 승인 상태 변경을 분리 (수정으로는 승인 상태를 바꿀 수 없음)
# - 승인 상태 전이 규칙 검사, 거절 사유/검토 시각 기록
#
# api/routes/admin.py에서 사용
# =====================================================================================

import uuid
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from festa_box.core.error_codes import ErrorCode
from festa_box.core.errors import AppError
from festa_box.models import Event
from festa_box.models.enums import ApprovalStatus
from festa_box.repositories import event_repo, region_repo
from festa_box.schemas.admin import (
    AdminEventDetailRes,
    AdminEventListReq,
    AdminEventListRes,
    AdminEventRes,
    EventApprovalReq,
    EventApprovalRes,
    EventUpdateReq,
)

# 허용하는 승인 상태 전이 (현재 상태 → 바꿀 수 있는 상태)
# 같은 상태로 변경, PENDING으로 되돌리기는 허용하지 않음
ALLOWED_TRANSITIONS: dict[ApprovalStatus, set[ApprovalStatus]] = {
    ApprovalStatus.PENDING: {ApprovalStatus.APPROVED, ApprovalStatus.REJECTED},
    ApprovalStatus.APPROVED: {ApprovalStatus.REJECTED},     # 게시 중단
    ApprovalStatus.REJECTED: {ApprovalStatus.APPROVED},     # 재승인
}


def get_or_404(db: Session, event_id: uuid.UUID) -> Event:
    """
    (db, event_id) -> Event
    승인 상태와 관계없이 이벤트 조회, 없으면 EVENT_NOT_FOUND
    """
    event = event_repo.get_detail(db, event_id)
    if event is None:
        raise AppError(ErrorCode.EVENT_NOT_FOUND, detail={"event_id": str(event_id)})
    return event


def list_events(db: Session, req: AdminEventListReq, today: date) -> AdminEventListRes:
    """
    (db, req, today) -> AdminEventListRes
    승인 상태(기본 PENDING)와 출처로 이벤트 목록 조회, 먼저 들어온 순
    """
    events, total = event_repo.list_for_admin(
        db,
        approval_status=req.approval_status,
        source=req.source,
        offset=(req.page - 1) * req.size,
        limit=req.size,
    )
    return AdminEventListRes(
        items=[AdminEventRes.from_model(event, today) for event in events],
        page=req.page,
        size=req.size,
        total_count=total,
    )


def get_event(db: Session, event_id: uuid.UUID, today: date) -> AdminEventDetailRes:
    """
    (db, event_id, today) -> AdminEventDetailRes
    승인 전 이벤트도 포함해 상세 조회 (승인 여부 판단용)
    """
    return AdminEventDetailRes.from_model(get_or_404(db, event_id), today)


def update_event(
    db: Session, event_id: uuid.UUID, req: EventUpdateReq, today: date
) -> AdminEventDetailRes:
    """
    (db, event_id, req, today) -> AdminEventDetailRes
    보낸 필드만 수정, 승인 상태는 바꾸지 않음
    - 수정 후 end_date < start_date면 REQ_INVALID_PARAM (한쪽 날짜만 보낸 경우 포함)
    - 바꾸려는 지역 코드가 없으면 REQ_INVALID_PARAM
    - info는 보낸 항목만 수정, info: null이면 상세 정보 삭제
    source = TOURAPI 이벤트는 다음 동기화 때 TourAPI 값으로 덮어써질 수 있음
    """
    event = get_or_404(db, event_id)
    fields = req.model_dump(exclude_unset=True, exclude={"info"})

    start_date = fields.get("start_date", event.start_date)
    end_date = fields.get("end_date", event.end_date)
    if end_date < start_date:
        raise AppError(
            ErrorCode.REQ_INVALID_PARAM,
            "end_date는 start_date보다 빠를 수 없습니다",
            detail={"start_date": str(start_date), "end_date": str(end_date)},
        )

    # 스키마에서 두 코드를 함께 보내도록 검사하므로 하나만 확인
    if "lDongRegnCd" in fields and not region_repo.exists_code(
        db, fields["lDongRegnCd"], fields["lDongSignguCd"]
    ):
        raise AppError(
            ErrorCode.REQ_INVALID_PARAM,
            "없는 지역 코드입니다",
            detail={k: fields[k] for k in ("lDongRegnCd", "lDongSignguCd")},
        )

    if fields:
        event_repo.update_fields(db, event, fields)
    if "info" in req.model_fields_set:
        if req.info is None:
            event_repo.delete_info(db, event.event_id)
        else:
            info_fields = req.info.model_dump(exclude_unset=True)
            event_repo.upsert_info(db, event.event_id, info_fields)
    db.commit()

    # 지역 변경, updated_at 등 DB에서 바뀐 값을 다시 읽어 응답
    db.expire_all()
    return AdminEventDetailRes.from_model(get_or_404(db, event_id), today)


def change_approval(
    db: Session, event_id: uuid.UUID, req: EventApprovalReq
) -> EventApprovalRes:
    """
    (db, event_id, req) -> EventApprovalRes
    승인/거절, 전이 규칙에 없는 변경이면 EVENT_INVALID_STATUS_TRANSITION(409)
    APPROVED면 거절 사유를 비우고, 상태가 바뀔 때마다 reviewed_at 갱신
    (PENDING으로 변경, 사유 없는 거절은 스키마에서 이미 거부)
    """
    event = get_or_404(db, event_id)
    current, target = event.approval_status, req.approval_status

    if target not in ALLOWED_TRANSITIONS[current]:
        raise AppError(
            ErrorCode.EVENT_INVALID_STATUS_TRANSITION,
            f"{current}에서 {target}(으)로 변경할 수 없습니다",
            detail={"current": current, "target": target},
        )

    event_repo.update_fields(
        db,
        event,
        {
            "approval_status": target,
            "reject_reason": req.reject_reason if target == ApprovalStatus.REJECTED
            else None,
            "reviewed_at": datetime.now(UTC),
        },
    )
    db.commit()
    return EventApprovalRes.model_validate(event)
