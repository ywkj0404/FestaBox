# =====================================================================================
# tests/test_config.py
# core/config.py 테스트 (APP_ENV 선택, .env 파일 로드, 필수값누락 시 CONFIG_ERROR)
#
# 실제 .env.dev / .env.prod 대신 tmp_path에 임시 .env 파일을 만들어 사용
# =====================================================================================

import pytest

from festa_box.core import config
from festa_box.core.config import Settings, get_app_env, get_settings
from festa_box.core.errors import AppError

ENV_KEYS = (
    "APP_ENV",
    "DATABASE_URL",
    "TOURAPI_SERVICE_KEY",
    "ADMIN_PASSWORD_HASH",
    "SYNC_YEAR_RANGE",
)

# 필수값이 모두 들어 있는 .env 내용 (개발용: 올해만 동기화)
VALID_ENV = (
    "DATABASE_URL=postgresql://dev\n"
    "TOURAPI_SERVICE_KEY=service-key\n"
    "ADMIN_PASSWORD_HASH=hash\n"
    "SYNC_YEAR_RANGE=0\n"
)

# 배포용 .env 내용 (배포 DB, 현재 연도 ±3년 동기화)
PROD_ENV = VALID_ENV.replace("postgresql://dev", "postgresql://prod").replace(
    "SYNC_YEAR_RANGE=0", "SYNC_YEAR_RANGE=3"
)


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    """
    (monkeypatch, tmp_path) -> tmp_path
    OS 환경변수를 비우고 ROOT_DIR을 tmp_path로 바꿔서 실제 .env
 파일을 읽지 않도록 함
    get_settings() 캐시도 테스트 전후로 비움
    """
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(config, "ROOT_DIR", tmp_path)
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def write_env(root, name, content):
    """
    (root, name, content) -> None
    root 아래에 .env 파일을 만듦
    """
    (root / name).write_text(content, encoding="utf-8")


# ---- get_app_env ----

def test_app_env_default_is_dev():
    assert get_app_env() == "dev"


def test_app_env_prod(monkeypatch):
    monkeypatch.setenv("APP_ENV", "prod")
    assert get_app_env() == "prod"


def test_app_env_normalizes_case_and_space(monkeypatch):
    monkeypatch.setenv("APP_ENV", " PROD ")
    assert get_app_env() == "prod"


def test_app_env_invalid_raises(monkeypatch):
    monkeypatch.setenv("APP_ENV", "stage")
    with pytest.raises(AppError, match="CONFIG_ERROR"):
        get_app_env()


# ---- get_settings ----

def test_loads_env_dev(isolated_env):
    write_env(isolated_env, ".env.dev", VALID_ENV)

    settings = get_settings()

    assert isinstance(settings, Settings)
    assert settings.app_env == "dev"
    assert settings.database_url == "postgresql://dev"
    assert settings.tourapi_service_key == "service-key"
    assert settings.admin_password_hash == "hash"
    assert settings.sync_year_range == 0


def test_loads_env_prod_when_app_env_prod(isolated_env, monkeypatch):
    write_env(isolated_env, ".env.dev", VALID_ENV)
    write_env(isolated_env, ".env.prod", PROD_ENV)
    monkeypatch.setenv("APP_ENV", "prod")

    settings = get_settings()

    assert settings.app_env == "prod"
    assert settings.database_url == "postgresql://prod"
    assert settings.sync_year_range == 3


def test_os_env_overrides_sync_year_range(isolated_env, monkeypatch):
    write_env(isolated_env, ".env.dev", VALID_ENV)
    monkeypatch.setenv("SYNC_YEAR_RANGE", "1")

    assert get_settings().sync_year_range == 1


def test_os_env_overrides_file(isolated_env, monkeypatch):
    write_env(isolated_env, ".env.dev", VALID_ENV)
    monkeypatch.setenv("DATABASE_URL", "postgresql://override")

    assert get_settings().database_url == "postgresql://override"


def test_missing_env_file_raises():
    with pytest.raises(AppError, match="CONFIG_ERROR.*환경변수 파일이 없습니다"):
        get_settings()


def test_missing_required_values_raises(isolated_env):
    write_env(isolated_env, ".env.dev", "DATABASE_URL=postgresql://dev\n")

    with pytest.raises(AppError, match="CONFIG_ERROR") as exc_info:
        get_settings()

    # 누락된 키 이름이 메시지에 포함되어야 함
    message = str(exc_info.value)
    assert "TOURAPI_SERVICE_KEY" in message
    assert "ADMIN_PASSWORD_HASH" in message
    assert "SYNC_YEAR_RANGE" in message     # 기본값 없이 env마다 지정해야 함
    assert "DATABASE_URL" not in message


def test_invalid_type_raises(isolated_env):
    env = VALID_ENV.replace("SYNC_YEAR_RANGE=0", "SYNC_YEAR_RANGE=abc")
    write_env(isolated_env, ".env.dev", env)

    with pytest.raises(AppError, match="CONFIG_ERROR.*SYNC_YEAR_RANGE"):
        get_settings()


def test_settings_is_cached(isolated_env):
    write_env(isolated_env, ".env.dev", VALID_ENV)

    assert get_settings() is get_settings()