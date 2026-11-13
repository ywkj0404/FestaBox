# =====================================================================================
# festa_box/api/deps.py
# 라우터에서 쓰는 dependency 모음 (DB 세션, KST 오늘 날짜)
#
# api/routes/에서 사용 (테스트에서는 app.dependency_overrides로 교체)
# =====================================================================================

from datetime import date
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from festa_box.db.session import get_db
from festa_box.schemas.event import today_kst


def get_today() -> date:
    """
    () -> date
    진행 상태 계산 기준 날짜 (KST 오늘), 테스트에서 고정 날짜로 교체
    """
    return today_kst()


# 요청 단위 DB 세션
DbSession = Annotated[Session, Depends(get_db)]

# KST 기준 오늘 날짜
Today = Annotated[date, Depends(get_today)]
