# =====================================================================================
# festa_box/main.py
# fastapi의 엔트리포인트, 앱 생성과 기동 시 테이블 생성, 전역 exception handler 등록,
# 헬스체크 엔드포인트
#
# `uv run fastapi dev`로 실행 (pyproject.toml의 [tool.fastapi])
# =====================================================================================

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

# models를 import해야 Base.metadata에 모든 테이블이 등록됨
import festa_box.models  # noqa: F401
from festa_box.core.config import get_settings
from festa_box.core.errors import register_exception_handlers
from festa_box.db.base import Base
from festa_box.db.session import get_db, get_engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """
    (app) -> AsyncGenerator[None]
    서버 기동 시 실행, 없는 테이블만 생성 (이미 있는 테이블은 건드리지 않음)
    """
    Base.metadata.create_all(get_engine())
    yield


app = FastAPI(title="festa-box", lifespan=lifespan)
register_exception_handlers(app)


@app.get("/health")
def health(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    """
    (db) -> dict
    서버와 DB 연결 상태 확인
    DB에 접속할 수 없으면 전역 handler가 DB_UNAVAILABLE(503) ErrorRes로 응답
    """
    db.execute(text("SELECT 1"))
    return {"status": "ok", "env": get_settings().app_env, "db": "ok"}
