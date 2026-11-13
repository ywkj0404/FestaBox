# =====================================================================================
# festa_box/tourapi/client.py
# TourAPI(KorService2) 호출, 페이지 순회, 응답 검증
# resultCode, 통신 오류, 게이트웨이 에러(키/한도, JSON 또는 XML)를 TourApiError로 변환
#
# services/sync_service.py에서 사용
# =====================================================================================

import json
import logging
import xml.etree.ElementTree as ET
from typing import Any, Self
from urllib.parse import unquote

import httpx
from pydantic import BaseModel, ValidationError

from festa_box.core.config import get_settings
from festa_box.core.error_codes import ErrorCode
from festa_box.core.errors import AppError
from festa_box.tourapi.schemas import (
    DetailImageParams,
    DetailIntroParams,
    FestivalItem,
    ImageItem,
    IntroItem,
    LdongCodeParams,
    LdongItem,
    SearchFestivalParams,
    TourApiBody,
    TourApiCommonParams,
    TourApiResponse,
)

logger = logging.getLogger(__name__)

# 국문 관광정보 서비스 주소
BASE_URL = "https://apis.data.go.kr/B551011/KorService2"

# 정상 응답 코드, 데이터 없음 코드 (끝 두 자리 기준, 실제 정상 응답은 "0000")
NORMAL_CODE = "00"
NO_DATA_CODE = "03"

# TourAPI resultCode / returnReasonCode → 내부 코드 (README Error 섹션 1번 표)
RESULT_CODE_MAP = {
    "01": ErrorCode.TOUR_APPLICATION_ERROR,
    "02": ErrorCode.TOUR_DB_ERROR,
    "04": ErrorCode.TOUR_HTTP_ERROR,
    "05": ErrorCode.TOUR_TIMEOUT,
    "10": ErrorCode.TOUR_INVALID_PARAM,
    "11": ErrorCode.TOUR_MISSING_PARAM,
    "12": ErrorCode.TOUR_SERVICE_NOT_FOUND,
    "20": ErrorCode.TOUR_ACCESS_DENIED,
    "21": ErrorCode.TOUR_KEY_TEMP_DISABLED,
    "22": ErrorCode.TOUR_LIMIT_EXCEEDED,
    "30": ErrorCode.TOUR_KEY_NOT_REGISTERED,
    "31": ErrorCode.TOUR_KEY_EXPIRED,
    "32": ErrorCode.TOUR_IP_NOT_ALLOWED,
    "33": ErrorCode.TOUR_UNSIGNED_CALL,
    "99": ErrorCode.TOUR_UNKNOWN,
}


class TourApiError(AppError):
    """
    TourAPI 호출 실패 예외, 어떤 요청이 어떤 코드로 실패했는지 보관
    sync_service가 error_code를 보고 재시도/이월/중단을 결정
    """
    endpoint: str                   # 예: searchFestival2
    result_code: str                # TourAPI resultCode / returnReasonCode (없으면 "")
    result_msg: str                 # TourAPI 메시지 또는 오류 설명
    params: dict[str, Any]          # 요청 파라미터 (serviceKey 제외)

    def __init__(
        self,
        error_code: ErrorCode,
        endpoint: str,
        params: dict[str, Any],
        *,
        result_code: str = "",
        result_msg: str = "",
        cause: Exception | None = None,
    ):
        self.endpoint = endpoint
        self.result_code = result_code
        self.result_msg = result_msg
        self.params = {k: v for k, v in params.items() if k != "serviceKey"}
        super().__init__(
            error_code,
            f"{endpoint}: {error_code.message} [{result_code}] {result_msg}".strip(),
            detail={"endpoint": endpoint, "params": self.params},
            cause=cause,
        )


def normalize_result_code(code: str) -> str:
    """
    (code) -> str
    "0000", "00", "0030", "30"처럼 자릿수가 다른 코드를 끝 두 자리로 통일
    """
    code = code.strip()
    return code[-2:].zfill(2) if code.isdigit() else code


def map_result_code(code: str) -> ErrorCode:
    """
    (code) -> ErrorCode
    TourAPI 코드를 내부 코드로 변환, 표에 없는 코드는 TOUR_UNKNOWN
    """
    return RESULT_CODE_MAP.get(normalize_result_code(code), ErrorCode.TOUR_UNKNOWN)


def read_gateway_error(text: str) -> tuple[str, str] | None:
    """
    (text) -> (code, msg) | None
    공공데이터포털 게이트웨이 에러(키 미등록, 한도 초과 등)의 returnReasonCode 추출
    JSON({"OpenAPI_ServiceResponse": ...}) 또는 XML 형식, 게이트웨이 에러가 아니면 None
    """
    try:
        data = json.loads(text)
    except ValueError:
        return read_xml_code(text)

    if not isinstance(data, dict) or "OpenAPI_ServiceResponse" not in data:
        return None
    header = data["OpenAPI_ServiceResponse"].get("cmmMsgHeader") or {}
    return (
        str(header.get("returnReasonCode", "")),
        str(header.get("errMsg") or header.get("returnAuthMsg") or ""),
    )


def read_xml_code(text: str) -> tuple[str, str] | None:
    """
    (text) -> (code, msg) | None
    XML 응답에서 returnReasonCode(게이트웨이) 또는 resultCode(일반 헤더) 추출
    XML이 아니거나 코드가 없으면 None
    """
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return None

    tags = [("returnReasonCode", "errMsg"), ("resultCode", "resultMsg")]
    for code_tag, msg_tag in tags:
        code = root.findtext(f".//{code_tag}")
        if code:
            return code.strip(), (root.findtext(f".//{msg_tag}") or "").strip()
    return None


class TourApiClient:
    """
    TourAPI 호출 클라이언트, with 문으로 열고 닫음
    예) with create_tourapi_client() as client: client.fetch_regions()
    테스트에서는 transport에 httpx.MockTransport를 넣어 실제 호출 없이 사용
    """
    service_key: str            # URL 디코딩된 서비스키 (httpx가 다시 인코딩함)
    num_of_rows: int            # 한 페이지 항목 수 (개발 중에는 작게 두어 한도 절약)

    def __init__(
        self,
        service_key: str,
        *,
        base_url: str = BASE_URL,
        num_of_rows: int = 1000,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ):
        # 공공데이터포털의 "인코딩 키"를 넣어도 이중 인코딩되지 않도록 디코딩
        self.service_key = unquote(service_key)
        self.num_of_rows = num_of_rows
        self._http = httpx.Client(
            base_url=base_url, timeout=timeout, transport=transport
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    # ---- 공개 메서드 (endpoint별 조회) ----

    def fetch_regions(self) -> list[LdongItem]:
        """
        () -> list[LdongItem]
        ldongCode2로 시도 + 시군구 전체 목록 조회 (모든 페이지)
        """
        params = LdongCodeParams(**self._common())
        raw_items = self._fetch_all("ldongCode2", params)
        return self._validate_items("ldongCode2", LdongItem, raw_items)

    def search_festivals(
        self,
        year: int,
        sd_code: str | None = None,
        sgg_code: str | None = None,
    ) -> list[FestivalItem]:
        """
        (year, sd_code, sgg_code) -> list[FestivalItem]
        searchFestival2로 해당 연도(0101 ~ 1231)에 걸친 행사 조회 (모든 페이지)
        """
        params = SearchFestivalParams(
            **self._common(),
            eventStartDate=f"{year}0101",
            eventEndDate=f"{year}1231",
            lDongRegnCd=sd_code,
            lDongSignguCd=sgg_code,
        )
        raw_items = self._fetch_all("searchFestival2", params)
        return self._validate_items("searchFestival2", FestivalItem, raw_items)

    def fetch_intro(self, content_id: str) -> IntroItem | None:
        """
        (content_id) -> IntroItem | None
        detailIntro2로 소개정보 조회, 없으면 None
        """
        params = DetailIntroParams(**self._common(), contentId=content_id)
        raw_items = self._fetch_all("detailIntro2", params)
        items = self._validate_items("detailIntro2", IntroItem, raw_items)
        return items[0] if items else None

    def fetch_images(self, content_id: str) -> list[ImageItem]:
        """
        (content_id) -> list[ImageItem]
        detailImage2로 이미지 목록 조회, 없으면 빈 리스트
        """
        params = DetailImageParams(**self._common(), contentId=content_id)
        raw_items = self._fetch_all("detailImage2", params)
        return self._validate_items("detailImage2", ImageItem, raw_items)

    # ---- 요청/응답 처리 ----

    def request(self, endpoint: str, params: TourApiCommonParams) -> httpx.Response:
        """
        (endpoint, params) -> httpx.Response
        TourAPI에 GET 요청, 통신 오류는 TOUR_CONN_TIMEOUT / TOUR_CONN_FAILED
        (고정값 저장 스크립트에서 원본 응답을 받을 때도 사용)
        """
        query = params.to_query()
        try:
            return self._http.get(f"/{endpoint}", params=query)
        except httpx.TimeoutException as e:
            raise TourApiError(
                ErrorCode.TOUR_CONN_TIMEOUT, endpoint, query, result_msg=str(e), cause=e
            ) from e
        except httpx.TransportError as e:
            raise TourApiError(
                ErrorCode.TOUR_CONN_FAILED, endpoint, query, result_msg=str(e), cause=e
            ) from e

    def parse_response(
        self, endpoint: str, query: dict[str, Any], res: httpx.Response
    ) -> TourApiBody | None:
        """
        (endpoint, query, res) -> TourApiBody | None
        응답을 검증해서 바디 반환, 데이터 없음(03)이면 None
        확인 순서: 게이트웨이 에러 → HTTP 상태 → JSON 디코딩 → 응답 구조 → resultCode
        """

        def fail(code: ErrorCode, result_code: str = "", msg: str = "", cause=None):
            return TourApiError(
                code, endpoint, query, result_code=result_code, result_msg=msg,
                cause=cause,
            )

        # 키/한도 문제는 게이트웨이가 HTTP 상태와 관계없이 별도 형식으로 응답
        gateway = read_gateway_error(res.text)
        if gateway is not None:
            code, msg = gateway
            mapped = map_result_code(code)
            if normalize_result_code(code) == NORMAL_CODE:
                mapped = ErrorCode.TOUR_UNKNOWN     # XML 정상 응답은 파싱 불가
            raise fail(mapped, code, msg)

        if res.status_code >= 500:
            raise fail(ErrorCode.TOUR_HTTP_5XX, str(res.status_code), res.text[:200])
        if res.status_code >= 400:
            raise fail(ErrorCode.TOUR_HTTP_4XX, str(res.status_code), res.text[:200])

        try:
            data = res.json()
        except ValueError as e:
            # JSON처럼 보이는데 깨졌으면 PARSE_ERROR, 그 밖의 형식이면 TOUR_UNKNOWN
            looks_json = res.text.lstrip().startswith(("{", "["))
            code = ErrorCode.TOUR_PARSE_ERROR if looks_json else ErrorCode.TOUR_UNKNOWN
            raise fail(code, msg=res.text[:200], cause=e) from e

        # 정상 응답은 {"response": {"header": ...}}
        # 파라미터 오류는 header 없이 최상위에 {"resultCode": ..., "resultMsg": ...}
        payload = data.get("response", data) if isinstance(data, dict) else data
        is_flat = isinstance(payload, dict) and "header" not in payload
        if is_flat and "resultCode" in payload:
            payload = {"header": payload}
        try:
            parsed = TourApiResponse.model_validate(payload)
        except ValidationError as e:
            raise fail(ErrorCode.TOUR_SCHEMA_ERROR, msg=str(e)[:200], cause=e) from e

        result_code = normalize_result_code(parsed.header.resultCode)
        if result_code == NO_DATA_CODE:
            return None
        if result_code != NORMAL_CODE:
            raise fail(
                map_result_code(result_code),
                parsed.header.resultCode,
                parsed.header.resultMsg,
            )
        if parsed.body is None:
            raise fail(ErrorCode.TOUR_SCHEMA_ERROR, msg="정상 응답에 body가 없습니다")
        return parsed.body

    def _common(self) -> dict[str, Any]:
        """
        () -> dict
        Params 생성에 넘길 공통 값 (서비스키, 페이지 크기)
        """
        return {"serviceKey": self.service_key, "numOfRows": self.num_of_rows}

    def _fetch_all(
        self, endpoint: str, params: TourApiCommonParams
    ) -> list[dict[str, Any]]:
        """
        (endpoint, params) -> list[dict]
        1페이지부터 totalCount만큼 모일 때까지 페이지를 넘기며 원본 항목 수집
        """
        items: list[dict[str, Any]] = []
        params.pageNo = 1

        while True:
            res = self.request(endpoint, params)
            body = self.parse_response(endpoint, params.to_query(), res)
            if body is None:
                break
            items.extend(body.items)
            # 빈 페이지가 오면 totalCount와 달라도 무한 반복하지 않도록 종료
            if not body.items or len(items) >= body.totalCount:
                break
            params.pageNo += 1

        return items

    def _validate_items[T: BaseModel](
        self, endpoint: str, model: type[T], raw_items: list[dict[str, Any]]
    ) -> list[T]:
        """
        (endpoint, model, raw_items) -> list[T]
        항목을 하나씩 검증, 필드 누락/형식 오류 항목은 TOUR_ITEM_INVALID로 로그 후 스킵
        """
        valid: list[T] = []
        for raw in raw_items:
            try:
                valid.append(model.model_validate(raw))
            except ValidationError as e:
                logger.warning(
                    "%s %s 항목 스킵 (contentid=%s): %s",
                    ErrorCode.TOUR_ITEM_INVALID.code,
                    endpoint,
                    raw.get("contentid"),
                    e.errors(include_url=False),
                )
        return valid


def create_tourapi_client(**kwargs: Any) -> TourApiClient:
    """
    (**kwargs) -> TourApiClient
    설정의 TOURAPI_SERVICE_KEY로 클라이언트 생성, kwargs는 TourApiClient에 그대로 전달
    """
    return TourApiClient(get_settings().tourapi_service_key, **kwargs)
