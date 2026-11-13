# =====================================================================================
# tests/api/test_regions_api.py
# GET /api/regions, GET /api/regions/{sd_code}/events 테스트
#
# client, regions, events fixture는 tests/conftest.py, tests/api/conftest.py에 정의
# 오늘 날짜는 tests/api/conftest.py의 TODAY(2026-05-10)로 고정
# =====================================================================================

import pytest


def test_list_regions(client, regions):
    res = client.get("/api/regions")

    assert res.status_code == 200
    assert res.json() == {
        "items": [
            {"sd_code": "11", "sd_name": "서울특별시", "sgg_code": "110", "sgg_name": "종로구"},
            {"sd_code": "11", "sd_name": "서울특별시", "sgg_code": "140", "sgg_name": "중구"},
            {"sd_code": "26", "sd_name": "부산광역시", "sgg_code": "260", "sgg_name": "동래구"},
        ]
    }


def test_list_regions_empty(client):
    res = client.get("/api/regions")

    assert res.status_code == 200
    assert res.json() == {"items": []}


# ---- 지역별 이벤트 목록 ----
# events: ended(부산 26-260), ongoing(서울 11-110), upcoming(서울 11-140),
#         pending/rejected(서울 11-110, client에는 안 보임)

def titles(res) -> list[str]:
    return [item["title"] for item in res.json()["items"]]


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/api/regions/11/events", ["ongoing", "upcoming"]),            # 서울 전체
        ("/api/regions/11/events?sgg_code=110", ["ongoing"]),           # 종로구만
        ("/api/regions/11/events?sgg_code=140", ["upcoming"]),          # 중구만
        ("/api/regions/26/events", ["ended"]),                          # 부산 전체
    ],
)
def test_list_region_events(client, events, path, expected):
    res = client.get(path)

    assert res.status_code == 200
    assert titles(res) == expected
    assert res.json()["total_count"] == len(expected)


def test_region_events_item_shape(client, events):
    [item] = client.get("/api/regions/11/events?sgg_code=110").json()["items"]

    assert item["status"] == "ONGOING"
    assert item["thumbnail_url"] == "https://img/poster.jpg"
    assert item["region"]["sgg_name"] == "종로구"


def test_region_events_same_as_event_list_filter(client, events):
    # /api/events?sd_code=...와 같은 결과
    by_region = client.get("/api/regions/11/events?sgg_code=110").json()
    by_filter = client.get("/api/events?sd_code=11&sgg_code=110").json()

    assert by_region == by_filter


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("status=UPCOMING", ["upcoming"]),
        ("status=ENDED", []),
        ("from_date=2026-05-12", ["upcoming"]),
        ("page=2&size=1", ["upcoming"]),
    ],
)
def test_region_events_with_filters(client, events, query, expected):
    assert titles(client.get(f"/api/regions/11/events?{query}")) == expected


def test_region_events_pagination_info(client, events):
    body = client.get("/api/regions/11/events?page=2&size=1").json()
    assert (body["page"], body["size"], body["total_count"]) == (2, 1, 2)


def test_region_events_empty_region(client, regions):
    # 지역은 있지만 이벤트가 없으면 빈 목록
    res = client.get("/api/regions/26/events")

    assert res.status_code == 200
    assert res.json()["items"] == []


@pytest.mark.parametrize(
    "path",
    ["/api/regions/99/events", "/api/regions/11/events?sgg_code=999"],
)
def test_region_events_region_not_found(client, events, path):
    res = client.get(path)

    assert res.status_code == 404
    assert res.json()["code"] == "REGION_NOT_FOUND"


@pytest.mark.parametrize(
    "query",
    ["size=101", "from_date=2026-05-03&to_date=2026-05-01"],
)
def test_region_events_invalid_param(client, events, query):
    res = client.get(f"/api/regions/11/events?{query}")

    assert res.status_code == 400
    assert res.json()["code"] == "REQ_INVALID_PARAM"


def test_region_events_validation_error(client, events):
    res = client.get("/api/regions/11/events?status=SOON")

    assert res.status_code == 422
    assert res.json()["code"] == "REQ_VALIDATION_ERROR"
