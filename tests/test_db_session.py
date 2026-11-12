# =====================================================================================
# tests/test_db_session.py
# db/session.py 테스트 (개발 DB/테스트 DB 연결, engine 캐시, get_db 세션 열기/닫기)
#
# 실제 .env.dev의 DATABASE_URL, TEST_DATABASE_URL로 로컬 PostgreSQL에 접속
# 데이터는 쓰지 않고 SELECT만 실행
# =====================================================================================

import pytest
from sqlalchemy import Engine, make_url, text
from sqlalchemy.orm import Session, sessionmaker

from festa_box.core.config import get_settings
from festa_box.db import session as db_session
from festa_box.db.session import create_db_engine, get_db, get_engine


@pytest.fixture(scope="module")
def test_engine() -> Engine:
    """
    () -> Engine
    TEST_DATABASE_URL로 만든 테스트 DB engine, 값이 없으면 테스트를 건너뜀
    """
    test_url = get_settings().database_url
    if not test_url:
        pytest.fail(".env.dev에 TEST_DATABASE_URL이 없습니다")
    engine = create_db_engine(test_url)
    yield engine
    engine.dispose()


@pytest.fixture
def test_sessionmaker(monkeypatch, test_engine) -> sessionmaker[Session]:
    """
    (monkeypatch, test_engine) -> sessionmaker[Session]
    get_db()가 개발 DB 대신 테스트 DB 세션을 열도록 get_sessionmaker를 바꿔 끼움
    """
    factory = sessionmaker(bind=test_engine, expire_on_commit=False)
    monkeypatch.setattr(db_session, "get_sessionmaker", lambda: factory)
    return factory


# ---- 연결 ----

def test_dev_db_connection():
    engine = get_engine()
    expected_db = make_url(get_settings().database_url).database

    with engine.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar_one() == 1
        assert conn.execute(text("SELECT current_database()")).scalar_one() == (
            expected_db
        )


def test_test_db_connection(test_engine):
    expected_db = test_engine.url.database

    with test_engine.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar_one() == 1
        assert conn.execute(text("SELECT current_database()")).scalar_one() == (
            expected_db
        )


# ---- engine ----

def test_engine_is_cached():
    assert get_engine() is get_engine()


def test_engine_uses_pre_ping():
    assert get_engine().pool._pre_ping is True


# ---- get_db ----

def test_get_db_yields_session_and_closes(test_sessionmaker):
    gen = get_db()
    session = next(gen)

    assert isinstance(session, Session)
    assert session.execute(text("SELECT 1")).scalar_one() == 1
    assert session.in_transaction()

    # 요청이 끝나면 세션이 닫혀 트랜잭션이 정리되어야 함
    with pytest.raises(StopIteration):
        next(gen)
    assert not session.in_transaction()


def test_get_db_closes_on_exception(test_sessionmaker):
    gen = get_db()
    session = next(gen)
    session.execute(text("SELECT 1"))

    # 요청 처리 중 예외가 나도 세션은 닫히고 예외는 그대로 전달되어야 함
    with pytest.raises(RuntimeError):
        gen.throw(RuntimeError("request failed"))
    assert not session.in_transaction()
