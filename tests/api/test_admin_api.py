# =====================================================================================
# tests/api/test_admin_api.py
# /api/admin/events 테스트 (인증, 승인 대기 목록, 상세, 수정, 승인/거절)
#
# client, db_session, regions, events fixture는 tests/conftest.py, tests/api/conftest.py
# events: ended/ongoing/upcoming(APPROVED), pending(PENDING), rejected(REJECTED)
# =====================================================================================

import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
import pytest
from sqlalchemy import update

from festa_box.core.config import get_settings
from festa_box.models import Event
from festa_box.models.enums import ApprovalStatus, EventSource

PASSWORD = "admin-secret"

# 인증 헤더
AUTH = {"X-Admin-Password": PASSWORD}

# client 이벤트 추가 요청 바디 (종로구, 2026-06-01 ~ 06-02)
NEW_EVENT = {
    "title": "사용자 축제",
    "start_date": "2026-06-01",
    "end_date": "2026-06-02",
    "lDongRegnCd": "11",
    "lDongSignguCd": "110",
}


@pytest.fixture(autouse=True)
def admin_hash(monkeypatch):
    """
    설정의 ADMIN_PASSWORD_HASH를 PASSWORD의 해시로 교체 (rounds를 낮춰 빠르게)
    """
    password_hash = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=4))
    monkeypatch.setattr(get_settings(), "admin_password_hash", password_hash.decode())


def url(event=None, suffix: str = "") -> str:
    """
    (event, suffix) -> str
    어드민 이벤트 API 주소 (event가 없으면 목록)
    """
    base = "/api/admin/events"
    if event is None:
        return base
    event_id = event if isinstance(event, (str, uuid.UUID)) else event.event_id
    return f"{base}/{event_id}{suffix}"


def error_code(res) -> str:
    return res.json()["code"]


def client_titles(client) -> list[str]:
    """
    (client) -> list[str]
    client 이벤트 목록에 보이는 제목
    """
    return [item["title"] for item in client.get("/api/events").json()["items"]]


# ---- 인증 ----

@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "", None),
        ("get", "/{id}", None),
        ("patch", "/{id}", {"title": "x"}),
        ("patch", "/{id}/approval", {"approval_status": "APPROVED"}),
    ],
)
@pytest.mark.parametrize(
    "headers",
    [{}, {"X-Admin-Password": ""}, {"X-Admin-Password": "wrong"}],
)
def test_unauthorized(client, events, method, path, body, headers):
    path = "/api/admin/events" + path.format(id=events["pending"].event_id)

    res = client.request(method, path, json=body, headers=headers)

    assert res.status_code == 401
    assert error_code(res) == "ADMIN_UNAUTHORIZED"


def test_unauthorized_before_validation(client, events):
    # 인증 실패가 요청 바디 검증보다 먼저 (바디 형식을 노출하지 않음)
    res = client.patch(url(events["pending"], "/approval"), json={"bad": 1})
    assert res.status_code == 401


def test_unauthorized_does_not_change_event(client, db_session, events):
    pending = events["pending"]
    client.patch(url(pending, "/approval"), json={"approval_status": "APPROVED"})

    db_session.refresh(pending)
    assert pending.approval_status == ApprovalStatus.PENDING


# ---- 목록 ----

def test_list_pending_by_default(client, events):
    res = client.get(url(), headers=AUTH)

    assert res.status_code == 200
    body = res.json()
    assert (body["page"], body["size"], body["total_count"]) == (1, 20, 1)
    [item] = body["items"]
    assert item["event"]["title"] == "pending"
    assert item["source"] == "TOURAPI"
    assert item["approval_status"] == "PENDING"
    assert item["created_at"] is not None


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("approval_status=REJECTED", ["rejected"]),
        ("approval_status=APPROVED", ["ended", "ongoing", "upcoming"]),
        ("source=TOURAPI", ["pending"]),
        ("source=USER", []),
    ],
)
def test_list_filters(client, events, query, expected):
    body = client.get(f"{url()}?{query}", headers=AUTH).json()
    assert sorted(item["event"]["title"] for item in body["items"]) == expected


def test_list_oldest_first_and_pagination(client, db_session, events):
    # 사용자 요청 2건을 추가하고, 한 트랜잭션 안이라 created_at이 같으므로 직접 지정
    for title in ("user-new", "user-old"):
        client.post("/api/events", json={**NEW_EVENT, "title": title})
    base = datetime(2026, 5, 1, tzinfo=UTC)
    created_at = {
        "user-old": base,
        "pending": base + timedelta(days=1),
        "user-new": base + timedelta(days=2),
    }
    for title, at in created_at.items():
        db_session.execute(
            update(Event).where(Event.title == title).values(created_at=at)
        )
    db_session.commit()

    page1 = client.get(f"{url()}?size=2", headers=AUTH).json()
    page2 = client.get(f"{url()}?size=2&page=2", headers=AUTH).json()
    users = client.get(f"{url()}?source=USER", headers=AUTH).json()

    assert [i["event"]["title"] for i in page1["items"]] == ["user-old", "pending"]
    assert [i["event"]["title"] for i in page2["items"]] == ["user-new"]
    assert page1["total_count"] == 3
    assert [i["source"] for i in users["items"]] == ["USER", "USER"]


def test_list_size_over_max(client, events):
    res = client.get(f"{url()}?size=101", headers=AUTH)

    assert res.status_code == 400
    assert error_code(res) == "REQ_INVALID_PARAM"


# ---- 상세 ----

@pytest.mark.parametrize("title", ["pending", "rejected", "ongoing"])
def test_get_event_any_status(client, events, title):
    res = client.get(url(events[title]), headers=AUTH)

    assert res.status_code == 200
    body = res.json()
    assert body["event"]["title"] == title
    assert body["approval_status"] == events[title].approval_status


def test_get_event_detail_shape(client, events):
    body = client.get(url(events["ongoing"]), headers=AUTH).json()

    assert body["info"]["eventplace"] == "광장"
    assert len(body["images"]) == 2
    assert body["source"] == "TOURAPI"
    assert (body["reject_reason"], body["reviewed_at"]) == (None, None)
    assert body["updated_at"] is not None


def test_get_missing_event(client, events):
    res = client.get(url(uuid.uuid4()), headers=AUTH)

    assert res.status_code == 404
    assert error_code(res) == "EVENT_NOT_FOUND"


# ---- 수정 ----

def test_update_only_sent_fields(client, events):
    pending = events["pending"]

    res = client.patch(url(pending), json={"title": "수정된 제목"}, headers=AUTH)

    assert res.status_code == 200
    body = res.json()
    assert body["event"]["title"] == "수정된 제목"
    assert body["event"]["addr1"] == "pending 주소"         # 안 보낸 필드는 유지
    assert body["approval_status"] == "PENDING"             # 승인 상태는 그대로


def test_update_clears_nullable_field(client, events):
    res = client.patch(url(events["pending"]), json={"addr1": None}, headers=AUTH)
    assert res.json()["event"]["addr1"] is None


def test_update_region(client, events):
    res = client.patch(
        url(events["pending"]),
        json={"lDongRegnCd": "26", "lDongSignguCd": "260"},
        headers=AUTH,
    )

    assert res.status_code == 200
    assert res.json()["event"]["region"]["sgg_name"] == "동래구"


def test_update_info_partial_merge(client, events):
    ongoing = events["ongoing"]

    res = client.patch(url(ongoing), json={"info": {"program": "공연"}}, headers=AUTH)

    info = res.json()["info"]
    assert info["program"] == "공연"
    assert info["eventplace"] == "광장"         # 안 보낸 info 항목은 유지


def test_update_info_create_and_delete(client, events):
    pending = events["pending"]

    created = client.patch(
        url(pending), json={"info": {"agelimit": "전체"}}, headers=AUTH
    )
    deleted = client.patch(url(pending), json={"info": None}, headers=AUTH)

    assert created.json()["info"]["agelimit"] == "전체"
    assert deleted.json()["info"] is None


def test_update_empty_body(client, events):
    res = client.patch(url(events["pending"]), json={}, headers=AUTH)

    assert res.status_code == 200
    assert res.json()["event"]["title"] == "pending"


@pytest.mark.parametrize(
    "body",
    [
        {"end_date": "2026-05-08"},                             # 기존 시작일(05-09)보다 빠름
        {"start_date": "2026-05-12"},                           # 기존 종료일(05-11)보다 늦음
        {"start_date": "2026-05-12", "end_date": "2026-05-10"},
        {"lDongRegnCd": "99", "lDongSignguCd": "999"},          # 없는 지역
        {"lDongRegnCd": "26"},                                  # 지역 코드 하나만
        {"title": None},                                        # NOT NULL 필드를 null로
    ],
)
def test_update_invalid_param(client, db_session, events, body):
    pending = events["pending"]

    res = client.patch(url(pending), json=body, headers=AUTH)

    assert res.status_code == 400
    assert error_code(res) == "REQ_INVALID_PARAM"
    db_session.refresh(pending)
    assert (pending.title, str(pending.start_date)) == ("pending", "2026-05-09")


def test_update_cannot_change_approval_status(client, db_session, events):
    pending = events["pending"]

    res = client.patch(url(pending), json={"approval_status": "APPROVED"}, headers=AUTH)

    assert res.status_code == 422
    assert error_code(res) == "REQ_VALIDATION_ERROR"
    db_session.refresh(pending)
    assert pending.approval_status == ApprovalStatus.PENDING


def test_update_missing_event(client, events):
    res = client.patch(url(uuid.uuid4()), json={"title": "x"}, headers=AUTH)
    assert res.status_code == 404


# ---- 승인/거절 ----

def test_approve_pending_shows_in_client_list(client, events):
    pending = events["pending"]
    assert "pending" not in client_titles(client)

    res = client.patch(
        url(pending, "/approval"), json={"approval_status": "APPROVED"}, headers=AUTH
    )

    assert res.status_code == 200
    body = res.json()
    assert body["event_id"] == str(pending.event_id)
    assert (body["approval_status"], body["reject_reason"]) == ("APPROVED", None)
    assert body["reviewed_at"] is not None
    assert "pending" in client_titles(client)
    assert client.get(f"/api/events/{pending.event_id}").status_code == 200


def test_reject_pending(client, events):
    pending = events["pending"]

    res = client.patch(
        url(pending, "/approval"),
        json={"approval_status": "REJECTED", "reject_reason": "정보 부족"},
        headers=AUTH,
    )

    body = res.json()
    assert (body["approval_status"], body["reject_reason"]) == ("REJECTED", "정보 부족")
    assert client.get(f"/api/events/{pending.event_id}").status_code == 404


def test_reject_approved_hides_from_client(client, events):
    ongoing = events["ongoing"]

    res = client.patch(
        url(ongoing, "/approval"),
        json={"approval_status": "REJECTED", "reject_reason": "게시 중단"},
        headers=AUTH,
    )

    assert res.status_code == 200
    assert "ongoing" not in client_titles(client)


def test_reapprove_rejected_clears_reason(client, db_session, events):
    rejected = events["rejected"]
    rejected.reject_reason = "이전 사유"
    db_session.commit()

    res = client.patch(
        url(rejected, "/approval"), json={"approval_status": "APPROVED"}, headers=AUTH
    )

    assert (res.json()["approval_status"], res.json()["reject_reason"]) == (
        "APPROVED",
        None,
    )


def test_reviewed_at_updated_on_each_change(client, events):
    pending = events["pending"]
    path = url(pending, "/approval")

    first = client.patch(
        path, json={"approval_status": "APPROVED"}, headers=AUTH
    ).json()["reviewed_at"]
    second = client.patch(
        path, json={"approval_status": "REJECTED", "reject_reason": "x"}, headers=AUTH
    ).json()["reviewed_at"]

    assert second > first


@pytest.mark.parametrize(
    ("title", "target"),
    [
        ("pending", "PENDING"),         # PENDING으로 변경 불가
        ("ongoing", "APPROVED"),        # 같은 상태
        ("rejected", "REJECTED"),       # 같은 상태
        ("ongoing", "PENDING"),         # PENDING으로 되돌리기
    ],
)
def test_invalid_transition(client, db_session, events, title, target):
    event = events[title]
    before = event.approval_status

    res = client.patch(
        url(event, "/approval"),
        json={"approval_status": target, "reject_reason": "사유"},
        headers=AUTH,
    )

    assert res.status_code == 409
    assert error_code(res) == "EVENT_INVALID_STATUS_TRANSITION"
    db_session.refresh(event)
    assert event.approval_status == before


@pytest.mark.parametrize("reason", [None, "", "   "])
def test_reject_without_reason(client, events, reason):
    res = client.patch(
        url(events["pending"], "/approval"),
        json={"approval_status": "REJECTED", "reject_reason": reason},
        headers=AUTH,
    )

    assert res.status_code == 400
    assert error_code(res) == "REJECT_REASON_REQUIRED"


def test_approval_missing_event(client, events):
    res = client.patch(
        url(uuid.uuid4(), "/approval"),
        json={"approval_status": "APPROVED"},
        headers=AUTH,
    )
    assert res.status_code == 404


def test_user_request_full_flow(client, regions):
    # client 추가 요청 → 어드민 목록에 PENDING → 승인 → client 목록에 노출
    event_id = client.post("/api/events", json=NEW_EVENT).json()["event_id"]

    [item] = client.get(url(), headers=AUTH).json()["items"]
    assert (item["event"]["event_id"], item["source"]) == (event_id, EventSource.USER)

    client.patch(
        url(event_id, "/approval"), json={"approval_status": "APPROVED"}, headers=AUTH
    )

    assert client_titles(client) == [NEW_EVENT["title"]]
