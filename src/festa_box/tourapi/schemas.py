# =====================================================================================
# festa_box/tourapi/schemas.py
# TourAPI 요청 파라미터와 응답 파싱 객체
# TourAPI는 모든 값을 문자열로, 빈 값은 ""로, 결과가 없으면 items를 ""로 내려줌
#
# tourapi/client.py, tourapi/mapper.py에서 사용
# =====================================================================================

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# ---- Request 파라미터 ----


class TourApiCommonParams(BaseModel):
    """
    모든 TourAPI 요청에 붙는 공통 파라미터
    to_query()로 쿼리 dict를 만들고, 값이 None인 파라미터는 요청에서 제외
    """
    numOfRows: int = 1000
    pageNo: int = 1
    MobileOS: str = "WEB"
    MobileApp: str = "festa-box"
    serviceKey: str                                     # 환경변수에서 주입
    response_type: str = Field("json", serialization_alias="_type")

    def to_query(self) -> dict[str, Any]:
        """
        () -> dict
        TourAPI 쿼리 파라미터 dict (None 제외, response_type → _type)
        """
        return self.model_dump(by_alias=True, exclude_none=True)


class SearchFestivalParams(TourApiCommonParams):
    """
    searchFestival2 (행사정보 조회), 한 번에 한 연도씩 조회
    """
    arrange: str = "C"                      # 수정일순
    eventStartDate: str                     # YYYYMMDD, 조회 연도의 0101
    eventEndDate: str                       # YYYYMMDD, 조회 연도의 1231
    lDongRegnCd: str | None = None
    lDongSignguCd: str | None = None
    lclsSystm1: str = "EV"


class DetailIntroParams(TourApiCommonParams):
    """
    detailIntro2 (소개정보 조회)
    """
    contentId: str
    contentTypeId: int = 15


class DetailImageParams(TourApiCommonParams):
    """
    detailImage2 (이미지정보 조회)
    """
    contentId: str
    imageYN: str = "Y"


class LdongCodeParams(TourApiCommonParams):
    """
    ldongCode2 (법정동 코드 조회)
    """
    lDongListYn: str = "Y"                  # 시도 + 시군구 전체 목록을 한 번에 조회


# ---- Response 파싱 객체 ----

class TourApiHeader(BaseModel):
    """
    응답 헤더, 정상은 resultCode = "0000"
    """
    resultCode: str
    resultMsg: str


class TourApiBody(BaseModel):
    """
    응답 바디, items는 항목별로 따로 검증하기 위해 dict 그대로 보관
    (항목 하나가 잘못돼도 나머지는 쓸 수 있도록 client에서 하나씩 검증)
    """
    items: list[dict[str, Any]]
    numOfRows: int
    pageNo: int
    totalCount: int

    @field_validator("items", mode="before")
    @classmethod
    def unwrap_items(cls, items: Any) -> Any:
        """
        {"item": [...]} → [...], 결과가 없을 때의 "" → []
        항목이 하나뿐이면 item이 list가 아닌 dict로 올 수 있어 list로 감쌈
        """
        if items in ("", None):
            return []
        if isinstance(items, dict):
            item = items.get("item", [])
            return [item] if isinstance(item, dict) else item
        return items


class TourApiResponse(BaseModel):
    """
    응답 전체 ({"response": {"header": ..., "body": ...}}의 response 부분)
    에러 응답은 body가 없을 수 있음
    """
    header: TourApiHeader
    body: TourApiBody | None = None


class TourApiItem(BaseModel):
    """
    TourAPI 항목 공통 부모, 빈 문자열은 None으로 바꾸고 정의되지 않은 필드는 무시
    필수 필드가 ""면 None이 되어 검증 실패 → client가 TOUR_ITEM_INVALID로 스킵
    """
    # 숫자로 오는 값(예: contentid)도 문자열로 받음
    model_config = ConfigDict(
        extra="ignore", str_strip_whitespace=True, coerce_numbers_to_str=True
    )

    @model_validator(mode="before")
    @classmethod
    def empty_to_none(cls, data: Any) -> Any:
        """
        항목 dict의 "" 값을 None으로 변환
        """
        if isinstance(data, dict):
            return {k: (None if v == "" else v) for k, v in data.items()}
        return data


class FestivalItem(TourApiItem):
    """
    searchFestival2 item
    날짜는 형식(숫자 8/14자리)만 확인, 실제 날짜 변환은 mapper에서 처리
    """
    contentid: str
    title: str
    eventstartdate: str = Field(pattern=r"^\d{8}$")     # YYYYMMDD
    eventenddate: str = Field(pattern=r"^\d{8}$")       # YYYYMMDD
    addr1: str | None = None
    addr2: str | None = None
    lDongRegnCd: str
    lDongSignguCd: str
    modifiedtime: str = Field(pattern=r"^\d{14}$")      # YYYYMMDDHHMMSS


class IntroItem(TourApiItem):
    """
    detailIntro2 item
    """
    contentid: str
    agelimit: str | None = None
    bookingplace: str | None = None
    discountinfofestival: str | None = None
    eventhomepage: str | None = None
    eventplace: str | None = None
    placeinfo: str | None = None
    playtime: str | None = None
    program: str | None = None
    sponsor1: str | None = None
    sponsor1tel: str | None = None
    sponsor2: str | None = None
    sponsor2tel: str | None = None
    usetimefestival: str | None = None


class ImageItem(TourApiItem):
    """
    detailImage2 item
    """
    contentid: str
    originimgurl: str                       # 원본 이미지 URL → EventImage.image_url
    imgname: str | None = None              # "포스터" 포함 시 EventImage.is_poster


class LdongItem(TourApiItem):
    """
    ldongCode2 item
    """
    lDongRegnCd: str
    lDongRegnNm: str
    lDongSignguCd: str
    lDongSignguNm: str
