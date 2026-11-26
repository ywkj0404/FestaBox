# =====================================================================================
# tests/api/test_events_api.py
# /api/events 테스트 (목록 필터/페이지네이션, 상세 조회, 추가 요청)
#
# client, db_session, regions, events fixture는 tests/conftest.py, tests/api/conftest.py
# 오늘 날짜는 tests/api/conftest.py의 TODAY(2026-05-10)로 고정
# =====================================================================================

import uuid

import pytest
from sqlalchemy import select

from festa_box.models import Event
from festa_box.models.enums import ApprovalStatus, EventSource

# 필수값이 모두 들어 있는 이벤트 추가 요청 바디
NEW_EVENT = {
    "title": "새 축제",
    "start_date": "2026-06-01",
    "end_date": "2026-06-03",
    "lDongRegnCd": "11",
    "lDongSignguCd": "110",
}


def titles(res) -> list[str]:
    return [item["title"] for item in res.json()["items"]]


def error_code(res) -> str:
    return res.json()["code"]


# ---- 목록 ----

def test_list_events_only_approved_in_start_date_order(client, events):
    res = client.get("/api/events")

    assert res.status_code == 200
    body = res.json()
    assert titles(res) == ["ended", "ongoing", "upcoming"]
    assert (body["page"], body["size"], body["total_count"]) == (1, 20, 3)
    statuses = [item["status"] for item in body["items"]]
    assert statuses == ["ENDED", "ONGOING", "UPCOMING"]


def test_list_event_item_shape(client, events):
    [item] = client.get("/api/events?status=ONGOING").json()["items"]

    assert item == {
        "event_id": str(events["ongoing"].event_id),
        "title": "ongoing",
        "start_date": "2026-05-09",
        "end_date": "2026-05-11",
        "status": "ONGOING",
        "addr1": "ongoing 주소",
        "addr2": None,
        "thumbnail_url": "https://img/poster.jpg",      # is_poster = True인 이미지
        "region": {
            "sd_code": "11", "sd_name": "서울특별시", "sgg_code": "110", "sgg_name": "종로구"
        },
    }


@pytest.mark.parametrize(
    ("status", "expected"),
    [("UPCOMING", ["upcoming"]), ("ONGOING", ["ongoing"]), ("ENDED", ["ended"])],
)
def test_list_events_by_status(client, events, status, expected):
    assert titles(client.get(f"/api/events?status={status}")) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("sd_code=11", ["ongoing", "upcoming"]),
        ("sd_code=11&sgg_code=140", ["upcoming"]),
        ("sd_code=26", ["ended"]),
    ],
)
def test_list_events_by_region(client, events, query, expected):
    assert titles(client.get(f"/api/events?{query}")) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("from_date=2026-05-11", ["ongoing", "upcoming"]),     # 05-11 이후에 끝나는
        ("to_date=2026-05-09", ["ended", "ongoing"]),          # 05-09 이전에 시작하는
        ("from_date=2026-05-03&to_date=2026-05-08", []),       # 겹치는 이벤트 없음
        ("from_date=2026-05-02&to_date=2026-05-02", ["ended"]),
        ("status=ONGOING&to_date=2026-05-08", []),             # 상태와 기간 함께
        ("status=UPCOMING&from_date=2026-05-21", ["upcoming"]),
    ],
)
def test_list_events_by_period(client, events, query, expected):
    assert titles(client.get(f"/api/events?{query}")) == expected


@pytest.mark.parametrize(
    ("page", "expected"),
    [(1, ["ended", "ongoing"]), (2, ["upcoming"]), (3, [])],
)
def test_list_events_pagination(client, events, page, expected):
    res = client.get(f"/api/events?page={page}&size=2")

    assert titles(res) == expected
    assert res.json()["total_count"] == 3


def test_list_events_empty(client, regions):
    body = client.get("/api/events").json()
    assert (body["items"], body["total_count"]) == ([], 0)


@pytest.mark.parametrize(
    "query",
    [
        "sd_code=99",                   # 없는 시도
        "sd_code=11&sgg_code=999",      # 없는 시군구
        "sgg_code=110",                 # sd_code 없이 sgg_code만
        "size=101",                     # 최대 100
        "from_date=2026-05-03&to_date=2026-05-01",
    ],
)
def test_list_events_invalid_param(client, events, query):
    res = client.get(f"/api/events?{query}")

    assert res.status_code == 400
    assert error_code(res) == "REQ_INVALID_PARAM"


@pytest.mark.parametrize("query", ["page=0", "status=SOON", "from_date=20260501"])
def test_list_events_validation_error(client, events, query):
    res = client.get(f"/api/events?{query}")

    assert res.status_code == 422
    assert error_code(res) == "REQ_VALIDATION_ERROR"


# ---- 상세 ----

def test_get_event_detail(client, events):
    event = events["ongoing"]

    res = client.get(f"/api/events/{event.event_id}")

    assert res.status_code == 200
    body = res.json()
    assert body["event"]["title"] == "ongoing"
    assert body["event"]["status"] == "ONGOING"
    assert body["info"]["eventplace"] == "광장"
    assert body["info"]["program"] is None
    assert [(img["image_url"], img["is_poster"]) for img in body["images"]] == [
        ("https://img/poster.jpg", True),
        ("https://img/photo.jpg", False),
    ]


def test_get_event_detail_without_info_and_images(client, events):
    body = client.get(f"/api/events/{events['ended'].event_id}").json()

    assert body["info"] is None
    assert body["images"] == []
    assert body["event"]["thumbnail_url"] is None


@pytest.mark.parametrize("title", ["pending", "rejected"])
def test_get_unapproved_event_is_not_found(client, events, title):
    res = client.get(f"/api/events/{events[title].event_id}")

    assert res.status_code == 404
    assert error_code(res) == "EVENT_NOT_FOUND"


def test_get_missing_event(client, events):
    res = client.get(f"/api/events/{uuid.uuid4()}")

    assert res.status_code == 404
    assert error_code(res) == "EVENT_NOT_FOUND"


def test_get_event_invalid_id(client, events):
    res = client.get("/api/events/not-a-uuid")

    assert res.status_code == 422
    assert error_code(res) == "REQ_VALIDATION_ERROR"


# ---- 추가 요청 ----

def test_create_event(client, db_session, regions):
    res = client.post(
        "/api/events",
        json={
            **NEW_EVENT,
            "addr1": "서울 종로구",
            "info": {"eventplace": "광장"},
            "image_urls": ["https://img/1.jpg", "https://img/2.jpg"],
            "poster_url": "https://img/2.jpg",
        },
    )

    assert res.status_code == 201
    body = res.json()
    assert body["approval_status"] == "PENDING"

    db_session.expire_all()
    event = db_session.get(Event, uuid.UUID(body["event_id"]))
    assert (event.source, event.approval_status) == (
        EventSource.USER,
        ApprovalStatus.PENDING,
    )
    assert event.content_id is None
    assert (event.title, event.addr1) == ("새 축제", "서울 종로구")
    assert event.info.eventplace == "광장"
    assert sorted((img.image_url, img.is_poster) for img in event.images) == [
        ("https://img/1.jpg", False),
        ("https://img/2.jpg", True),
    ]


def test_created_event_hidden_until_approved(client, regions):
    event_id = client.post("/api/events", json=NEW_EVENT).json()["event_id"]

    assert client.get(f"/api/events/{event_id}").status_code == 404
    assert client.get("/api/events").json()["total_count"] == 0


def test_create_event_minimal(client, db_session, regions):
    res = client.post("/api/events", json=NEW_EVENT)

    assert res.status_code == 201
    event = db_session.get(Event, uuid.UUID(res.json()["event_id"]))
    assert (event.info, event.images) == (None, [])


@pytest.mark.parametrize(
    "title",
    [
        "ongoing",          # 승인된 이벤트와 같음
        "  ONGOING ",       # 대소문자/앞뒤 공백만 다름
        "pending",          # 이미 요청돼 승인 대기 중
    ],
)
def test_create_duplicate_event(client, events, title):
    res = client.post(
        "/api/events",
        json={**NEW_EVENT, "title": title, "start_date": "2026-05-09"},
    )

    assert res.status_code == 409
    assert error_code(res) == "EVENT_REQUEST_DUPLICATE"


def test_create_event_same_as_rejected_is_allowed(client, events):
    res = client.post(
        "/api/events",
        json={**NEW_EVENT, "title": "rejected", "start_date": "2026-05-09"},
    )
    assert res.status_code == 201


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": "ongoing", "start_date": "2026-05-10"},                   # 시작일 다름
        {"title": "ongoing", "start_date": "2026-05-09", "lDongSignguCd": "140"},
    ],
)
def test_create_event_not_duplicate(client, events, overrides):
    res = client.post("/api/events", json={**NEW_EVENT, **overrides})
    assert res.status_code == 201


def test_create_event_unknown_region(client, regions):
    res = client.post("/api/events", json={**NEW_EVENT, "lDongSignguCd": "999"})

    assert res.status_code == 400
    assert error_code(res) == "REQ_INVALID_PARAM"


@pytest.mark.parametrize(
    "overrides",
    [
        {"end_date": "2026-05-31"},                     # 종료일이 시작일보다 빠름
        {"poster_url": "https://img/none.jpg"},         # image_urls에 없는 포스터
    ],
)
def test_create_event_invalid_param(client, regions, overrides):
    res = client.post("/api/events", json={**NEW_EVENT, **overrides})

    assert res.status_code == 400
    assert error_code(res) == "REQ_INVALID_PARAM"


@pytest.mark.parametrize(
    "body",
    [
        {k: v for k, v in NEW_EVENT.items() if k != "title"},     # 필수값 누락
        {**NEW_EVENT, "approval_status": "APPROVED"},               # 정의되지 않은 필드
    ],
)
def test_create_event_validation_error(client, db_session, regions, body):
    res = client.post("/api/events", json=body)

    assert res.status_code == 422
    assert error_code(res) == "REQ_VALIDATION_ERROR"
    assert db_session.scalars(select(Event)).all() == []
