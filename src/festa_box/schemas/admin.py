# =====================================================================================
# festa_box/schemas/admin.py
# admin과 주고받는 이벤트 관리 요청/응답 스키마 (승인 대기 목록, 수정, 승인/거절)
#
# api/routes/admin.py, services/admin_service.py에서 사용
# =====================================================================================

import uuid
from datetime import date, datetime
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from festa_box.models import Event
from festa_box.models.enums import ApprovalStatus, EventSource
from festa_box.schemas.common import PageReq, invalid_param, schema_error
from festa_box.schemas.event import (
    EventImageRes,
    EventInfoReq,
    EventInfoRes,
    EventRes,
)

# ---- Response ----


class AdminEventRes(BaseModel):
    """
    승인 대기 목록 항목, client용 EventRes에 관리 정보를 덧붙임
    """
    event: EventRes
    source: EventSource
    approval_status: ApprovalStatus
    created_at: datetime

    @classmethod
    def from_model(cls, event: Event, today: date | None = None) -> Self:
        """
        (event, today) -> AdminEventRes
        Event 모델로 응답 생성
        """
        return cls(
            event=EventRes.from_model(event, today),
            source=event.source,
            approval_status=event.approval_status,
            created_at=event.created_at,
        )


class AdminEventListRes(BaseModel):
    """
    승인 대기 목록 조회 응답
    """
    items: list[AdminEventRes]
    page: int
    size: int
    total_count: int


class AdminEventDetailRes(BaseModel):
    """
    이벤트 수정 응답, 수정 결과와 관리 정보를 모두 포함
    """
    event: EventRes
    info: EventInfoRes | None
    images: list[EventImageRes]
    source: EventSource
    approval_status: ApprovalStatus
    reject_reason: str | None
    reviewed_at: datetime | None
    updated_at: datetime

    @classmethod
    def from_model(cls, event: Event, today: date | None = None) -> Self:
        """
        (event, today) -> AdminEventDetailRes
        Event 모델과 연결된 info, images로 응답 생성
        """
        return cls(
            event=EventRes.from_model(event, today),
            info=EventInfoRes.model_validate(event.info) if event.info else None,
            images=[EventImageRes.model_validate(img) for img in event.images],
            source=event.source,
            approval_status=event.approval_status,
            reject_reason=event.reject_reason,
            reviewed_at=event.reviewed_at,
            updated_at=event.updated_at,
        )


class EventApprovalRes(BaseModel):
    """
    승인/거절 응답, Event 모델에서 바로 변환 (model_validate)
    """
    model_config = ConfigDict(from_attributes=True)

    event_id: uuid.UUID
    approval_status: ApprovalStatus
    reject_reason: str | None
    reviewed_at: datetime


# ---- Request ----

class AdminEventListReq(PageReq):
    """
    승인 대기 목록 조회 쿼리 파라미터, 기본은 PENDING 이벤트 전체
    """
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    source: EventSource | None = None


class EventUpdateReq(BaseModel):
    """
    이벤트 내용 수정, 보낸 필드만 수정 (서비스에서 model_dump(exclude_unset=True) 사용)
    approval_status는 이 요청으로 바꿀 수 없음 (extra="forbid"로 거부)
    """
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(None, min_length=1)
    start_date: date | None = None
    end_date: date | None = None            # 수정 후 start_date 이상 (서비스에서 확인)
    lDongRegnCd: str | None = Field(None, min_length=1)
    lDongSignguCd: str | None = Field(None, min_length=1)   # lDongRegnCd와 함께 수정
    addr1: str | None = None
    addr2: str | None = None
    info: EventInfoReq | None = None

    # 보내면 null일 수 없는 필드 (DB에서 NOT NULL)
    NOT_NULL_FIELDS: ClassVar[tuple[str, ...]] = (
        "title",
        "start_date",
        "end_date",
        "lDongRegnCd",
        "lDongSignguCd",
    )

    @model_validator(mode="after")
    def check_values(self) -> Self:
        """
        NOT NULL 필드에 null, 지역 코드 하나만 수정, 기간 역전이면 REQ_INVALID_PARAM
        한쪽 날짜만 보낸 경우의 기간 검사는 DB 값과 합쳐야 하므로 서비스에서 처리
        """
        for name in self.NOT_NULL_FIELDS:
            if name in self.model_fields_set and getattr(self, name) is None:
                raise invalid_param("{field}는 null로 수정할 수 없습니다", field=name)

        sent_codes = {"lDongRegnCd", "lDongSignguCd"} & self.model_fields_set
        if len(sent_codes) == 1:
            raise invalid_param("lDongRegnCd와 lDongSignguCd는 함께 수정해야 합니다")

        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise invalid_param("end_date는 start_date보다 빠를 수 없습니다")
        return self


class EventApprovalReq(BaseModel):
    """
    이벤트 승인/거절, APPROVED 또는 REJECTED로만 변경 가능
    현재 상태 기준 전이 규칙(같은 상태로 변경 등)은 서비스에서 확인
    """
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    approval_status: ApprovalStatus     # APPROVED | REJECTED만 허용
    reject_reason: str | None = None    # REJECTED일 때 필수

    @model_validator(mode="after")
    def check_values(self) -> Self:
        """
        PENDING으로 변경하면 EVENT_INVALID_STATUS_TRANSITION
        사유 없이 REJECTED면 REJECT_REASON_REQUIRED, APPROVED면 사유를 비움
        """
        if self.approval_status == ApprovalStatus.PENDING:
            raise schema_error(
                "EVENT_INVALID_STATUS_TRANSITION", "PENDING으로는 변경할 수 없습니다"
            )
        if self.approval_status == ApprovalStatus.REJECTED and not self.reject_reason:
            raise schema_error("REJECT_REASON_REQUIRED", "거절 사유가 필요합니다")
        if self.approval_status == ApprovalStatus.APPROVED:
            self.reject_reason = None
        return self
