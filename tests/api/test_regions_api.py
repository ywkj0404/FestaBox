# =====================================================================================
# tests/api/test_regions_api.py
# GET /api/regions 테스트
#
# client, regions fixture는 tests/conftest.py, tests/api/conftest.py에 정의
# =====================================================================================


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
