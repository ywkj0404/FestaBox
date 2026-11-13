# =====================================================================================
# festa_box/models/enums.py
# DB에 저장되는 Enum 정의 (값은 문자열로 저장)
#
# models/, schemas/, services/에서 사용
# =====================================================================================

from enum import StrEnum

from sqlalchemy import Enum


def db_enum(enum_cls: type[StrEnum]) -> Enum:
    """
    (enum_cls) -> sqlalchemy.Enum
    StrEnum을 VARCHAR + CHECK 제약 컬럼 타입으로 변환
    PostgreSQL 네이티브 enum 대신 문자열로 저장해서 값 추가/변경이 쉬움
    """
    return Enum(
        enum_cls,
        native_enum=False,
        create_constraint=True,     # Enum에 없는 값은 DB에서 거부
        length=20,                  # 나중에 긴 값을 추가해도 컬럼 길이 유지
    )


class EventSource(StrEnum):
    """
    이벤트가 어디서 들어왔는지
    """
    TOURAPI = "TOURAPI"     # TourAPI 동기화로 들어온 이벤트
    USER = "USER"           # client 추가 요청으로 들어온 이벤트


class ApprovalStatus(StrEnum):
    """
    이벤트 승인 상태, APPROVED만 client에서 조회 가능
    """
    PENDING = "PENDING"     # 어드민 컨펌 대기 (USER 이벤트 기본값)
    APPROVED = "APPROVED"   # client 조회 가능 (TOURAPI 이벤트 기본값)
    REJECTED = "REJECTED"   # 거절됨


class SyncJobType(StrEnum):
    """
    동기화 작업 종류
    """
    INITIAL = "INITIAL"     # DB가 비어 있을 때 전체 조회
    WEEKLY = "WEEKLY"       # 매주 수요일 변경점 조회


class SyncStatus(StrEnum):
    """
    동기화 작업 상태
    """
    RUNNING = "RUNNING"         # 실행 중
    DEFERRED = "DEFERRED"       # 일일 한도 초과로 다음날 이월
    COMPLETED = "COMPLETED"     # 정상 완료
    FAILED = "FAILED"           # 실패
    ABORTED = "ABORTED"         # 중단+알림 대상 에러로 중단


class SyncStep(StrEnum):
    """
    동기화 단계 (REGION → FESTIVAL → INTRO → IMAGE 순서로 진행)
    """
    REGION = "REGION"           # ldongCode2
    FESTIVAL = "FESTIVAL"       # searchFestival2
    INTRO = "INTRO"             # detailIntro2
    IMAGE = "IMAGE"             # detailImage2


class SyncQueueStatus(StrEnum):
    """
    이월 대상 항목의 처리 상태
    """
    PENDING = "PENDING"     # 처리 대기
    DONE = "DONE"           # 처리 완료
    FAILED = "FAILED"       # 재시도 후에도 실패
