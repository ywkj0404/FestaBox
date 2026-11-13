# =====================================================================================
# festa_box/core/error_codes.py
# README Error 섹션의 내부 코드, HTTP 상태, 기본 메시지, 발생 위치 정의
#
# core/errors.py, tourapi/client.py, services/에서 사용
# =====================================================================================

from enum import Enum, StrEnum, unique


class ErrorSource(StrEnum):
    """
    에러가 발생한 위치
    """
    TOURAPI = "TOURAPI"     # TourAPI 응답/통신
    DB = "DB"               # DB 연결/쿼리
    REQUEST = "REQUEST"     # client/admin 요청
    SERVER = "SERVER"       # 서버 설정, 처리되지 않은 예외
    SYNC = "SYNC"           # 동기화 작업


@unique
class ErrorCode(Enum):
    """
    내부 에러 코드, 멤버 이름이 곧 코드 (ErrorCode["EVENT_NOT_FOUND"]로 조회 가능)
    AppError(ErrorCode.EVENT_NOT_FOUND)처럼 사용
    TourAPI/동기화 코드는 client에 노출하지 않으므로 HTTP 상태는 500으로 둠
    """

    # ---- 1. TourAPI resultCode ----
    TOUR_APPLICATION_ERROR = (500, "TourAPI 어플리케이션 에러", ErrorSource.TOURAPI)
    TOUR_DB_ERROR = (500, "TourAPI 측 DB 에러", ErrorSource.TOURAPI)
    TOUR_HTTP_ERROR = (500, "TourAPI HTTP 에러", ErrorSource.TOURAPI)
    TOUR_TIMEOUT = (500, "TourAPI 서비스 연결 실패", ErrorSource.TOURAPI)
    TOUR_INVALID_PARAM = (500, "TourAPI 요청 파라미터 오류", ErrorSource.TOURAPI)
    TOUR_MISSING_PARAM = (500, "TourAPI 필수 파라미터 누락", ErrorSource.TOURAPI)
    TOUR_SERVICE_NOT_FOUND = (500, "TourAPI 서비스 없음/폐기", ErrorSource.TOURAPI)
    TOUR_ACCESS_DENIED = (500, "TourAPI 서비스 접근 거부", ErrorSource.TOURAPI)
    TOUR_KEY_TEMP_DISABLED = (500, "TourAPI 키 일시 사용 불가", ErrorSource.TOURAPI)
    TOUR_LIMIT_EXCEEDED = (500, "TourAPI 일일 요청 한도 초과", ErrorSource.TOURAPI)
    TOUR_KEY_NOT_REGISTERED = (500, "TourAPI 미등록 키", ErrorSource.TOURAPI)
    TOUR_KEY_EXPIRED = (500, "TourAPI 키 활용기간 만료", ErrorSource.TOURAPI)
    TOUR_IP_NOT_ALLOWED = (500, "TourAPI 미등록 IP", ErrorSource.TOURAPI)
    TOUR_UNSIGNED_CALL = (500, "TourAPI 서명되지 않은 호출", ErrorSource.TOURAPI)
    TOUR_UNKNOWN = (500, "TourAPI 기타 에러", ErrorSource.TOURAPI)

    # ---- 2. TourAPI 통신/파싱 ----
    TOUR_CONN_TIMEOUT = (500, "TourAPI 요청 타임아웃", ErrorSource.TOURAPI)
    TOUR_CONN_FAILED = (500, "TourAPI 연결 실패", ErrorSource.TOURAPI)
    TOUR_HTTP_5XX = (500, "TourAPI HTTP 5xx 응답", ErrorSource.TOURAPI)
    TOUR_HTTP_4XX = (500, "TourAPI HTTP 4xx 응답", ErrorSource.TOURAPI)
    TOUR_NON_JSON = (500, "TourAPI JSON이 아닌 응답", ErrorSource.TOURAPI)
    TOUR_PARSE_ERROR = (500, "TourAPI JSON 디코딩 실패", ErrorSource.TOURAPI)
    TOUR_SCHEMA_ERROR = (500, "TourAPI 응답 구조 불일치", ErrorSource.TOURAPI)
    TOUR_ITEM_INVALID = (500, "TourAPI 항목 필드 누락/형식 오류", ErrorSource.TOURAPI)
    TOUR_ITEM_DATE_RANGE = (500, "TourAPI 항목 종료일이 시작일보다 빠름", ErrorSource.TOURAPI)
    TOUR_REGION_UNKNOWN = (500, "TourAPI 항목의 지역 코드가 없음", ErrorSource.TOURAPI)

    # ---- 3. Client 요청 ----
    REQ_VALIDATION_ERROR = (422, "요청 형식이 올바르지 않습니다", ErrorSource.REQUEST)
    REQ_INVALID_PARAM = (400, "요청 값이 올바르지 않습니다", ErrorSource.REQUEST)
    EVENT_NOT_FOUND = (404, "이벤트를 찾을 수 없습니다", ErrorSource.REQUEST)
    REGION_NOT_FOUND = (404, "지역을 찾을 수 없습니다", ErrorSource.REQUEST)
    ROUTE_NOT_FOUND = (404, "존재하지 않는 경로입니다", ErrorSource.REQUEST)
    METHOD_NOT_ALLOWED = (405, "허용되지 않은 메서드입니다", ErrorSource.REQUEST)
    EVENT_REQUEST_DUPLICATE = (409, "이미 등록되었거나 요청된 이벤트입니다", ErrorSource.REQUEST)
    EVENT_INVALID_STATUS_TRANSITION = (
        409, "변경할 수 없는 승인 상태입니다", ErrorSource.REQUEST
    )
    REJECT_REASON_REQUIRED = (400, "거절 사유가 필요합니다", ErrorSource.REQUEST)
    ADMIN_UNAUTHORIZED = (401, "어드민 인증에 실패했습니다", ErrorSource.REQUEST)

    # ---- 4. DB ----
    DB_UNAVAILABLE = (503, "일시적으로 서비스를 이용할 수 없습니다", ErrorSource.DB)
    DB_TIMEOUT = (503, "요청 처리 시간이 초과되었습니다", ErrorSource.DB)
    DB_INTEGRITY_ERROR = (409, "이미 존재하거나 참조할 수 없는 데이터입니다", ErrorSource.DB)
    DB_TRANSACTION_ERROR = (500, "데이터 저장 중 오류가 발생했습니다", ErrorSource.DB)

    # ---- 5. 동기화 서비스 ----
    SYNC_ALREADY_RUNNING = (500, "이전 동기화가 아직 실행 중", ErrorSource.SYNC)
    SYNC_DEFERRED = (500, "한도 초과로 다음날 이월", ErrorSource.SYNC)
    SYNC_PARTIAL_FAILURE = (500, "일부 항목 동기화 실패", ErrorSource.SYNC)
    SYNC_ABORTED = (500, "동기화 작업 중단", ErrorSource.SYNC)

    # ---- 6. 서버 공통 ----
    CONFIG_ERROR = (500, "서버 설정 오류", ErrorSource.SERVER)
    INTERNAL_ERROR = (500, "서버 내부 오류가 발생했습니다", ErrorSource.SERVER)

    def __init__(self, http_status: int, message: str, source: ErrorSource):
        self.http_status = http_status  # client에 응답할 HTTP 상태
        self.message = message          # 기본 메시지 (AppError에서 바꿀 수 있음)
        self.source = source            # 발생 위치

    @property
    def code(self) -> str:
        """
        () -> str
        ErrorRes.code로 내려줄 문자열 (멤버 이름)
        """
        return self.name
