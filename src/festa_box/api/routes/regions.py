# =====================================================================================
# festa_box/api/routes/regions.py
# 지역 목록 조회, 지역별 이벤트 목록 조회 API
#
# main.py에서 등록
# =====================================================================================

from typing import Annotated

from fastapi import APIRouter, Query

from festa_box.api.deps import DbSession, Today
from festa_box.schemas.error import ErrorRes
from festa_box.schemas.event import EventListRes, RegionEventListReq
from festa_box.schemas.region import RegionListRes
from festa_box.services import event_service

router = APIRouter(prefix="/api/regions", tags=["regions"])


@router.get("", response_model=RegionListRes, summary="지역 목록 조회")
def list_regions(db: DbSession) -> RegionListRes:
    """
    시도 + 시군구 전체 목록 (이벤트 목록 필터, 추가 요청의 지역 선택에 사용)
    """
    return event_service.list_regions(db)


@router.get(
    "/{sd_code}/events",
    response_model=EventListRes,
    responses={
        400: {"model": ErrorRes, "description": "REQ_INVALID_PARAM"},
        404: {"model": ErrorRes, "description": "REGION_NOT_FOUND"},
    },
    summary="지역별 이벤트 목록 조회",
)
def list_region_events(
    sd_code: str,
    params: Annotated[RegionEventListReq, Query()],
    db: DbSession,
    today: Today,
) -> EventListRes:
    """
    시도 코드만 있으면 시도 전체, sgg_code도 있으면 해당 시군구의 승인된 이벤트 목록
    """
    return event_service.list_region_events(db, sd_code, params, today)
