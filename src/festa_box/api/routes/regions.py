# =====================================================================================
# festa_box/api/routes/regions.py
# 지역 목록 조회 API
#
# main.py에서 등록
# =====================================================================================

from fastapi import APIRouter

from festa_box.api.deps import DbSession
from festa_box.schemas.region import RegionListRes
from festa_box.services import event_service

router = APIRouter(prefix="/api/regions", tags=["regions"])


@router.get("", response_model=RegionListRes, summary="지역 목록 조회")
def list_regions(db: DbSession) -> RegionListRes:
    """
    시도 + 시군구 전체 목록 (이벤트 목록 필터, 추가 요청의 지역 선택에 사용)
    """
    return event_service.list_regions(db)
