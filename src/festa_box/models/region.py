# =====================================================================================
# festa_box/models/region.py
# Region 테이블 (TourAPI 법정동 코드 기준 시도/시군구)
#
# repositories/region_repo.py에서 사용
# =====================================================================================

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from festa_box.db.base import Base


class Region(Base):
    """
    시도 + 시군구 한 쌍이 한 행, (sd_code, sgg_code)가 복합 PK
    Event가 (lDongRegnCd, lDongSignguCd)로 참조
    """
    __tablename__ = "region"

    sd_code: Mapped[str] = mapped_column(String, primary_key=True)    # lDongRegnCd
    sgg_code: Mapped[str] = mapped_column(String, primary_key=True)   # lDongSignguCd
    sd_name: Mapped[str] = mapped_column(String)                      # lDongRegnNm
    sgg_name: Mapped[str] = mapped_column(String)                     # lDongSignguNm
