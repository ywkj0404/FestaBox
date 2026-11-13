# =====================================================================================
# tests/schemas/test_admin_schemas.py
# schemas/admin.py 테스트 (모델 → 응답 변환, 수정/승인 요청 검증 규칙)
#
# today, event fixture는 tests/schemas/conftest.py에 정의
# =====================================================================================

from datetime import datetime

import pytest
from pydantic import ValidationError

from festa_box.models.enums import ApprovalStatus, EventSource
from festa_box.schemas.admin import (
    AdminEventDetailRes,
    AdminEventListReq,
    AdminEventRes,
    EventApprovalReq,
    EventApprovalRes,
    EventUpdateReq,
)
from festa_box.schemas.event import KST, EventStatus


def error_types(exc_info) -> list[str]:
    """
    (exc_info) -> list[str]
    ValidationError의 에러 type 목록 (내부 코드 또는 pydantic 기본 type)
    """
    return [err["type"] for err in exc_info.value.errors()]


# ---- Response 변환 ----

def test_admin_event_res_from_model(event, today):
    res = AdminEventRes.from_model(event, today)

    assert res.event.status == EventStatus.ONGOING
    assert res.source == EventSource.TOURAPI
    assert res.approval_status == ApprovalStatus.APPROVED
    assert res.created_at == event.created_at


def test_admin_event_detail_res_from_model(event, today):
    event.approval_status = ApprovalStatus.REJECTED
    event.reject_reason = "중복 이벤트"
    event.reviewed_at = datetime(2026, 4, 3, 9, 0, tzinfo=KST)

    res = AdminEventDetailRes.from_model(event, today)

    assert res.event.thumbnail_url == "https://img/2.jpg"
    assert res.info.eventplace == "광화문 광장"
    assert len(res.images) == 2
    assert res.reject_reason == "중복 이벤트"
    assert res.reviewed_at == event.reviewed_at
    assert res.updated_at == event.updated_at


def test_event_approval_res_from_model(event):
    event.reviewed_at = datetime(2026, 4, 3, 9, 0, tzinfo=KST)

    res = EventApprovalRes.model_validate(event)

    assert res.event_id == event.event_id
    assert res.approval_status == ApprovalStatus.APPROVED
    assert res.reject_reason is None


# ---- AdminEventListReq ----

def test_admin_list_req_defaults():
    req = AdminEventListReq()
    assert (req.page, req.size) == (1, 20)
    assert req.approval_status == ApprovalStatus.PENDING
    assert req.source is None


def test_admin_list_req_size_over_max():
    with pytest.raises(ValidationError) as exc_info:
        AdminEventListReq(size=101)
    assert error_types(exc_info) == ["REQ_INVALID_PARAM"]


# ---- EventUpdateReq ----

def test_update_req_only_sent_fields():
    req = EventUpdateReq(title=" 수정된 제목 ", addr2=None)

    # 서비스는 exclude_unset으로 보낸 필드만 수정 (addr2는 null로 비우기)
    assert req.model_dump(exclude_unset=True) == {"title": "수정된 제목", "addr2": None}


def test_update_req_empty_body():
    assert EventUpdateReq().model_dump(exclude_unset=True) == {}


@pytest.mark.parametrize(
    "field", ["title", "start_date", "end_date", "lDongRegnCd", "lDongSignguCd"]
)
def test_update_req_not_null_field_set_to_null(field):
    body = {field: None}
    # 지역 코드는 함께 보내야 하므로 짝도 채워서 null 검사만 확인
    if field == "lDongRegnCd":
        body["lDongSignguCd"] = "110"
    if field == "lDongSignguCd":
        body["lDongRegnCd"] = "11"

    with pytest.raises(ValidationError) as exc_info:
        EventUpdateReq(**body)
    assert error_types(exc_info) == ["REQ_INVALID_PARAM"]


@pytest.mark.parametrize("field", ["lDongRegnCd", "lDongSignguCd"])
def test_update_req_only_one_region_code(field):
    with pytest.raises(ValidationError) as exc_info:
        EventUpdateReq(**{field: "11"})
    assert error_types(exc_info) == ["REQ_INVALID_PARAM"]


def test_update_req_both_region_codes():
    req = EventUpdateReq(lDongRegnCd="26", lDongSignguCd="260")
    assert (req.lDongRegnCd, req.lDongSignguCd) == ("26", "260")


def test_update_req_end_before_start():
    with pytest.raises(ValidationError) as exc_info:
        EventUpdateReq(start_date="2026-05-03", end_date="2026-05-01")
    assert error_types(exc_info) == ["REQ_INVALID_PARAM"]


def test_update_req_only_end_date():
    # 한쪽 날짜만 보내면 DB 값과 비교해야 하므로 스키마에서는 통과
    assert EventUpdateReq(end_date="2026-05-01").end_date is not None


def test_update_req_approval_status_forbidden():
    with pytest.raises(ValidationError) as exc_info:
        EventUpdateReq(approval_status="APPROVED")
    assert error_types(exc_info) == ["extra_forbidden"]


# ---- EventApprovalReq ----

def test_approval_req_approved_clears_reason():
    req = EventApprovalReq(approval_status="APPROVED", reject_reason="남은 사유")

    assert req.approval_status == ApprovalStatus.APPROVED
    assert req.reject_reason is None


def test_approval_req_rejected_with_reason():
    req = EventApprovalReq(approval_status="REJECTED", reject_reason=" 중복 이벤트 ")
    assert req.reject_reason == "중복 이벤트"


@pytest.mark.parametrize("reason", [None, "", "   "])
def test_approval_req_rejected_without_reason(reason):
    with pytest.raises(ValidationError) as exc_info:
        EventApprovalReq(approval_status="REJECTED", reject_reason=reason)
    assert error_types(exc_info) == ["REJECT_REASON_REQUIRED"]


def test_approval_req_pending_not_allowed():
    with pytest.raises(ValidationError) as exc_info:
        EventApprovalReq(approval_status="PENDING")
    assert error_types(exc_info) == ["EVENT_INVALID_STATUS_TRANSITION"]


def test_approval_req_unknown_status():
    with pytest.raises(ValidationError) as exc_info:
        EventApprovalReq(approval_status="DELETED")
    assert error_types(exc_info) == ["enum"]
