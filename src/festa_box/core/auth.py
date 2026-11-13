# =====================================================================================
# festa_box/core/auth.py
# 어드민 인증 dependency (임시: 패스워드 방식)
# X-Admin-Password 헤더를 ADMIN_PASSWORD_HASH(bcrypt)와 비교, 실패하면 401
# OAuth2 + JWT 도입 시 이 파일의 require_admin만 교체
#
# api/routes/admin.py에서 사용
# =====================================================================================

from typing import Annotated

import bcrypt
from fastapi import Security
from fastapi.security import APIKeyHeader

from festa_box.core.config import get_settings
from festa_box.core.error_codes import ErrorCode
from festa_box.core.errors import AppError

# 패스워드를 담는 요청 헤더 (/docs의 Authorize 버튼으로도 입력 가능)
admin_password_header = APIKeyHeader(
    name="X-Admin-Password",
    auto_error=False,
    description="어드민 패스워드 (HTTPS 환경에서만 사용)",
)

# bcrypt가 처리할 수 있는 패스워드 최대 길이 (byte)
BCRYPT_MAX_BYTES = 72


def verify_password(password: str, password_hash: str) -> bool:
    """
    (password, password_hash) -> bool
    평문 패스워드가 bcrypt 해시와 일치하는지 확인
    설정의 해시 형식이 잘못됐으면 CONFIG_ERROR (모든 요청이 실패하므로 서버 설정 문제)
    """
    password_bytes = password.encode("utf-8")
    # bcrypt는 72byte를 넘는 패스워드를 거부하므로 불일치로 처리
    if len(password_bytes) > BCRYPT_MAX_BYTES:
        return False
    try:
        return bcrypt.checkpw(password_bytes, password_hash.encode("utf-8"))
    except ValueError as e:
        raise AppError(
            ErrorCode.CONFIG_ERROR, "ADMIN_PASSWORD_HASH가 bcrypt 해시가 아닙니다", cause=e
        ) from e


def require_admin(
    password: Annotated[str | None, Security(admin_password_header)],
) -> None:
    """
    (password) -> None
    X-Admin-Password 헤더가 없거나 패스워드가 틀리면 ADMIN_UNAUTHORIZED(401)
    """
    password_hash = get_settings().admin_password_hash
    if not password or not verify_password(password, password_hash):
        raise AppError(ErrorCode.ADMIN_UNAUTHORIZED)
