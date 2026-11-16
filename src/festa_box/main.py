# =====================================================================================
# festa_box/main.py
# fastapi의 엔트리포인트, 앱 생성과 기동 시 테이블 생성, 전역 exception handler 등록,
# 라우터 등록(/api/regions, /api/events, /api/admin/events), 헬스체크 엔드포인트,
# web/ 정적 화면 서빙(/)
#
# `uv run fastapi dev`로 실행 (pyproject.toml의 [tool.fastapi])
# =====================================================================================

import logging
import threading
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

# models를 import해야 Base.metadata에 모든 테이블이 등록됨
import festa_box.models  # noqa: F401
from festa_box.api.routes import admin, events, regions
from festa_box.core.config import ROOT_DIR, get_settings
from festa_box.core.errors import register_exception_handlers
from festa_box.db.base import Base
from festa_box.db.session import get_db, get_engine
from festa_box.services.sync_service import run_sync_with_defaults

# 앱 로그(festa_box.*)를 INFO부터 출력 (uvicorn 로그는 uvicorn이 따로 출력)
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
)
logger = logging.getLogger(__name__)

# 정적 화면 파일 폴더 (프로젝트 루트의 web/)
WEB_DIR = ROOT_DIR / "web"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """
    (app) -> AsyncGenerator[None]
    서버 기동 시 실행, 없는 테이블만 생성 (이미 있는 테이블은 건드리지 않음)
    DB가 비어 있으면 INITIAL 동기화(또는 실행일이 된 이월 작업)를 백그라운드로 실행
    pytest(APP_ENV=test)에서는 실제 TourAPI를 호출하지 않도록 동기화하지 않음
    """
    Base.metadata.create_all(get_engine())

    if get_settings().app_env != "test":
        # 동기화는 오래 걸리므로 서버 기동을 막지 않도록 별도 스레드에서 실행
        threading.Thread(
            target=run_startup_sync, name="startup-sync", daemon=True
        ).start()
    yield


def run_startup_sync() -> None:
    """
    서버 기동 시 동기화 (WEEKLY는 scripts/run_sync.py에서만 실행)
    스레드 안에서 실행되므로 예외는 로그로만 남김
    """
    try:
        run_sync_with_defaults(allow_weekly=False)
    except Exception:
        logger.exception("기동 시 동기화 실패")


app = FastAPI(title="festa-box", lifespan=lifespan)
register_exception_handlers(app)
app.include_router(regions.router)
app.include_router(events.router)
app.include_router(admin.router)

# cors
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,      # 허용할 화면 주소
    allow_methods=["GET", "POST", "PATCH"],             # 사용하는 메서드만
    allow_headers=["Content-Type", "X-Admin-Password"], # 어드민 인증 헤더
    allow_credentials=False,                            # 쿠키 사용 안함
    max_age=600,                                        # 사전 요청 결과 10분 동안 캐시
)

@app.get("/health")
def health(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    """
    (db) -> dict
    서버와 DB 연결 상태 확인
    DB에 접속할 수 없으면 전역 handler가 DB_UNAVAILABLE(503) ErrorRes로 응답
    """
    db.execute(text("SELECT 1"))
    return {"status": "ok", "env": get_settings().app_env, "db": "ok"}


# web/ 화면을 루트(/)에서 정적 파일로 서빙 (/ 접속 시 index.html)
# "/"에 마운트하면 뒤에 등록한 경로를 가리므로 모든 라우터 등록 뒤 맨 마지막에 둠
# 폴더가 없으면 StaticFiles가 기동 시 에러를 내므로 있을 때만 마운트
if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
