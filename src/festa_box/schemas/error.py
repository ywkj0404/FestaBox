# =====================================================================================
# festa_box/schemas/error.py
# client에 내려주는 통일 에러 응답 스키마 (ErrorRes)
#
# core/errors.py에서 사용
# =====================================================================================

from typing import Any

from pydantic import BaseModel


class ErrorRes(BaseModel):
    """
    모든 에러 응답의 공통 형식, 전역 exception handler가 생성
    """
    code: str                               # core/error_codes.py의 내부 코드
    message: str                            # 사용자에게 보여줄 메시지
    detail: dict[str, Any] | None = None    # 필드 검증 오류 등 부가 정보
