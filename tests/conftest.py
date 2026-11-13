# =====================================================================================
# tests/conftest.py
# pytest 공용 설정, 실행 환경을 APP_ENV=test로 고정하고 테스트 DB fixture 제공
#
# pytest가 tests/ 아래 모든 테스트 파일보다 먼저 읽음
# =====================================================================================

import os

# festa_box 모듈을 import하기 전에 지정해야 .env.test(테스트 DB)를 읽음
# 셸에 APP_ENV=dev 등이 있어도 개발/배포 DB를 건드리지 않도록 덮어씀
os.environ["APP_ENV"] = "test"

from collections.abc import Generator  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import Engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from festa_box.db.base import Base  # noqa: E402
from festa_box.db.session import get_db, get_engine  # noqa: E402
from festa_box.main import app  # noqa: E402


@pytest.fixture(scope="session")
def db_engine() -> Generator[Engine]:
    """
    () -> Generator[Engine]
    테스트 DB engine, 시작할 때 테이블을 지우고 현재 모델 기준으로 다시 생성
    전체 테스트가 끝나면 연결 풀 정리
    """
    engine = get_engine()
    # 모델이 바뀌어도 create_all은 기존 테이블을 고치지 않으므로 매번 새로 만듦
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine) -> Generator[Session]:
    """
    (db_engine) -> Generator[Session]
    테스트 하나에 쓰는 테스트 DB 세션
    테스트 안에서 commit해도 끝나면 전부 rollback되어 다음 테스트에 영향 없음
    """
    connection = db_engine.connect()
    transaction = connection.begin()    # 테스트 전체를 감싸는 바깥 트랜잭션

    # 세션의 commit은 savepoint까지만 반영되고 바깥 트랜잭션은 열린 채로 유지
    session = Session(bind=connection, join_transaction_mode="create_savepoint")

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def client(db_session) -> Generator[TestClient]:
    """
    (db_session) -> Generator[TestClient]
    get_db를 db_session으로 바꿔 끼운 테스트용 API 클라이언트
    """
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
