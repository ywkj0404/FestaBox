# =====================================================================================
# festa_box/schemas/region.py
# 지역 응답 스키마 (RegionRes, RegionListRes)
#
# api/routes/regions.py, schemas/event.py에서 사용
# =====================================================================================

from pydantic import BaseModel, ConfigDict


class RegionRes(BaseModel):
    """
    시도 + 시군구 한 쌍, Region 모델에서 바로 변환 (model_validate)
    """
    model_config = ConfigDict(from_attributes=True)

    sd_code: str
    sd_name: str
    sgg_code: str
    sgg_name: str


class RegionListRes(BaseModel):
    """
    지역 목록 조회 응답
    """
    items: list[RegionRes]
