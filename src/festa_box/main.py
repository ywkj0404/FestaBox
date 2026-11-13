# =====================================================================================
# festa_box/main.py
# fastapi의 엔트리포인트, 앱 생성과 헬스체크 엔드포인트
#
# `uv run fastapi dev`로 실행 (pyproject.toml의 [tool.fastapi])
# =====================================================================================

from typing import Annotated

from fastapi import Depends, FastAPI, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from festa_box.core.config import get_settings
from festa_box.db.session import get_db

app = FastAPI(title="festa-box")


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
