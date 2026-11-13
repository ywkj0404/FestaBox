# =====================================================================================
# tests/core/test_auth.py
# core/auth.py 테스트 (bcrypt 패스워드 비교, 헤더 검사)
# =====================================================================================

import bcrypt
import pytest

from festa_box.core.auth import require_admin, verify_password
from festa_box.core.config import get_settings
from festa_box.core.error_codes import ErrorCode
from festa_box.core.errors import AppError

PASSWORD = "admin-secret"

# 테스트 속도를 위해 rounds를 낮춘 해시
PASSWORD_HASH = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=4)).decode()


@pytest.fixture
def admin_hash(monkeypatch):
    """
    설정의 ADMIN_PASSWORD_HASH를 PASSWORD의 해시로 교체
    """
    monkeypatch.setattr(get_settings(), "admin_password_hash", PASSWORD_HASH)


def test_verify_password_match():
    assert verify_password(PASSWORD, PASSWORD_HASH)


@pytest.mark.parametrize("password", ["wrong", "", PASSWORD + " ", "가" * 30])
def test_verify_password_mismatch(password):
    assert not verify_password(password, PASSWORD_HASH)


def test_verify_password_too_long():
    # bcrypt는 72byte까지만 처리, 그보다 길면 예외 대신 불일치
    assert not verify_password(PASSWORD + "x" * 100, PASSWORD_HASH)


def test_verify_password_invalid_hash():
    with pytest.raises(AppError) as exc_info:
        verify_password(PASSWORD, "not-a-bcrypt-hash")
    assert exc_info.value.error_code == ErrorCode.CONFIG_ERROR


def test_require_admin_ok(admin_hash):
    assert require_admin(PASSWORD) is None


@pytest.mark.parametrize("password", [None, "", "wrong"])
def test_require_admin_unauthorized(admin_hash, password):
    with pytest.raises(AppError) as exc_info:
        require_admin(password)
    assert exc_info.value.error_code == ErrorCode.ADMIN_UNAUTHORIZED
