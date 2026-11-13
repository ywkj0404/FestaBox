# =====================================================================================
# festa_box/main.py
# fastapi의 엔트리포인트, 앱 생성과 기동 시 테이블 생성, 헬스체크 엔드포인트
#
# `uv run fastapi dev`로 실행 (pyproject.toml의 [tool.fastapi])
# =====================================================================================

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

# models를 import해야 Base.metadata에 모든 테이블이 등록됨
import festa_box.models  # noqa: F401
from festa_box.core.config import get_settings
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


@app.get("/health")
def health(db: Annotated[Session, Depends(get_db)]) -> JSONResponse:
    """
    (db) -> JSONResponse
    서버와 DB 연결 상태 확인, DB에 접속할 수 없으면 503
    """
    app_env = get_settings().app_env    # 현재 실행 환경 (dev | prod | test)

    # TODO: 3단계에서 AppError 기반 에러 응답으로 교체
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "env": app_env, "db": "unreachable"},
        )

    return JSONResponse(content={"status": "ok", "env": app_env, "db": "ok"})
