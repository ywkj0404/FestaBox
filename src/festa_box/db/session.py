# =====================================================================================
# festa_box/db/session.py
# PostgreSQL engine과 세션 생성, 요청 단위 세션 dependency 제공
# engine은 처음 사용할 때 설정의 DATABASE_URL로 만들고 캐시해서 재사용
#
# api/deps.py, scripts/run_sync.py에서 사용
# =====================================================================================

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from festa_box.core.config import get_settings


def create_db_engine(database_url: str) -> Engine:
    """
    (database_url) -> Engine
    주어진 DB 주소로 engine 생성 (테스트 DB engine도 이 함수로 만듦)
    """
    # 풀에서 꺼낸 연결이 끊겨 있으면 다시 연결
    return create_engine(database_url, pool_pre_ping=True)


@lru_cache
def get_engine() -> Engine:
    """
    () -> Engine
    현재 APP_ENV 설정의 DATABASE_URL(개발 DB 또는 배포 DB)로 engine을 만들고 캐시
    """
    return create_db_engine(get_settings().database_url)


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    """
    () -> sessionmaker[Session]
    get_engine()에 연결된 세션 팩토리를 만들고 캐시
    """
    # commit 후에도 응답 직렬화 시 객체 속성을 다시 조회하지 않도록 expire 끔
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_db() -> Generator[Session]:
    """
    () -> Generator[Session]
    요청 하나에 세션 하나를 열어 주고 요청이 끝나면 닫는 FastAPI dependency
    commit은 서비스 계층에서 직접 호출, 닫을 때 commit 안 된 변경은 rollback됨
    """
    with get_sessionmaker()() as session:
        yield session
