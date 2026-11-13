# =====================================================================================
# tests/test_main.py
# fastapi의 엔트리포인트 테스트 (헬스체크, web/ 정적 화면 서빙)
#
# client, db_session fixture는 tests/conftest.py에 정의
# =====================================================================================

import pytest
from sqlalchemy.orm import Session

from festa_box.db.session import create_db_engine, get_db
from festa_box.main import WEB_DIR, app

# 접속할 수 없는 DB 주소 (닫혀 있는 포트)
UNREACHABLE_DB_URL = "postgresql://nobody@localhost:1/nothing"


def test_health_ok(client):
    res = client.get("/health")

    assert res.status_code == 200
    assert res.json() == {"status": "ok", "env": "test", "db": "ok"}


def test_health_db_unreachable(client):
    engine = create_db_engine(UNREACHABLE_DB_URL)

    def broken_db():
        with Session(bind=engine) as session:
            yield session

    # conftest의 client가 바꿔 끼운 get_db를 접속 불가 DB로 다시 덮어씀
    app.dependency_overrides[get_db] = broken_db
    res = client.get("/health")
    engine.dispose()

    # 전역 handler가 SQLAlchemy 연결 오류를 DB_UNAVAILABLE ErrorRes로 변환
    assert res.status_code == 503
    assert res.json() == {
        "code": "DB_UNAVAILABLE",
        "message": "일시적으로 서비스를 이용할 수 없습니다",
        "detail": None,
    }


# ---- web/ 정적 화면 ----

def test_root_serves_index_html(client):
    res = client.get("/")

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/html")
    assert res.text == (WEB_DIR / "index.html").read_text(encoding="utf-8")


def test_api_still_works_with_static_mount(client):
    # "/" 마운트가 앞서 등록한 API 경로를 가리지 않아야 함
    assert client.get("/api/regions").status_code == 200
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("path", ["/nothing.html", "/api/nothing", "/css/none.css"])
def test_missing_path_is_error_res(client, path):
    res = client.get(path)

    assert res.status_code == 404
    assert res.json()["code"] == "ROUTE_NOT_FOUND"


def test_static_method_not_allowed(client):
    res = client.post("/")

    assert res.status_code == 405
    assert res.json()["code"] == "METHOD_NOT_ALLOWED"
