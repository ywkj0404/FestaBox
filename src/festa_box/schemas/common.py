# =====================================================================================
# festa_box/schemas/common.py
# 여러 스키마에서 같이 쓰는 페이지 요청과 검증 에러 생성 함수
#
# schemas/event.py, schemas/admin.py에서 사용
# =====================================================================================

from typing import Any

from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

# 한 페이지 최대 항목 수
MAX_PAGE_SIZE = 100


def schema_error(code: str, message: str, **ctx: Any) -> PydanticCustomError:
    """
    (code, message, **ctx) -> PydanticCustomError
    검증 에러의 type을 Error 섹션의 내부 코드로 지정해서 생성
    3단계 exception handler가 type을 보고 422 대신 해당 코드의 HTTP 상태로 응답
    """
    return PydanticCustomError(code, message, ctx or None)


def invalid_param(message: str, **ctx: Any) -> PydanticCustomError:
    """
    (message, **ctx) -> PydanticCustomError
    형식은 맞지만 값이 잘못된 요청 (REQ_INVALID_PARAM, 400)
    """
    return schema_error("REQ_INVALID_PARAM", message, **ctx)


class PageReq(BaseModel):
    """
    목록 조회 쿼리 파라미터의 공통 페이지 정보
    EventListReq, AdminEventListReq가 상속
    """
    page: int = Field(1, ge=1)      # 1부터 시작
    size: int = Field(20, ge=1)     # 최대 MAX_PAGE_SIZE

    @field_validator("size")
    @classmethod
    def check_size(cls, size: int) -> int:
        """
        (size) -> size
        size가 MAX_PAGE_SIZE를 넘으면 REQ_INVALID_PARAM
        """
        if size > MAX_PAGE_SIZE:
            raise invalid_param(
                "size는 {max_size} 이하여야 합니다", max_size=MAX_PAGE_SIZE
            )
        return size
