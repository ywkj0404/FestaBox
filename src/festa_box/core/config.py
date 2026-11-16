# =====================================================================================
# festa_box/core/config.py
# APP_ENV(dev | prod | test)에 따라 .env.{APP_ENV} 파일을 읽어 설정 객체로 제공
# test는 pytest 전용 환경으로, tests/conftest.py에서 APP_ENV=test로 지정
# 필수 환경변수가 누락되면 서버 기동 시 CONFIG_ERROR로 실패
#
# 거의 모든 모듈에서 get_settings()로 사용
# =====================================================================================

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from festa_box.core.error_codes import ErrorCode
from festa_box.core.errors import AppError

# 프로젝트 루트 (src/festa_box/core/config.py 기준 세 단계 위)
ROOT_DIR = Path(__file__).resolve().parents[3]

# 허용하는 APP_ENV 값
APP_ENVS = ("dev", "prod", "test")


class Settings(BaseSettings):
    """
    환경변수 파일에서 읽어 온 앱 전역 설정
    직접 생성하지 않고 get_settings()로 받아서 사용
    """
    app_env: Literal["dev", "prod", "test"] = "dev" # 현재 실행 환경
    database_url: str                               # 개발/배포/테스트 DB 주소
    tourapi_service_key: str                        # TourAPI 서비스키
    admin_password_hash: str                        # 어드민 비밀번호 bcrypt 해시
    sync_year_range: int                            # 동기화 조회 연도 범위 (±N년)

    # cors setting
    cors_origins: str = """
        http://localhost:8080,
        http://127.0.0.1:8080,
        http://127.0.0.1:54918
    """

    @property
    def cors_origin_list(self) -> list[str]:
        """ 공백 제거, 빈 값 무시 """
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
    
    # 대소문자 구분 없이 DATABASE_URL → database_url로 매핑, 정의되지 않은 키는 무시
    model_config = SettingsConfigDict(
        env_file_encoding="utf-8",
        extra="ignore",
    )


def get_app_env() -> str:
    """
    () -> "dev" | "prod" | "test"
    OS 환경변수 APP_ENV를 읽어 실행 환경을 결정 (없으면 dev)
    """
    app_env = os.getenv("APP_ENV", "dev").strip().lower()
    if app_env not in APP_ENVS:
        raise AppError(
            ErrorCode.CONFIG_ERROR,
            f"APP_ENV는 {APP_ENVS} 중 하나여야 합니다 (현재: {app_env})",
        )
    return app_env


@lru_cache
def get_settings() -> Settings:
    """
    () -> Settings
    APP_ENV에 맞는 .env 파일을 읽어 설정 객체를 만들고 캐시해서 재사용
    """
    app_env = get_app_env()
    env_file = ROOT_DIR / f".env.{app_env}"    # 읽을 환경변수 파일 경로

    if not env_file.exists():
        raise AppError(ErrorCode.CONFIG_ERROR, f"환경변수 파일이 없습니다 ({env_file})")

    # OS 환경변수가 .env 파일 값보다 우선 적용됨
    try:
        return Settings(_env_file=env_file, app_env=app_env)
    except ValidationError as e:
        missing = [".".join(map(str, err["loc"])).upper() for err in e.errors()]
        raise AppError(
            ErrorCode.CONFIG_ERROR,
            f"환경변수 누락 또는 형식 오류 {missing} ({env_file.name})",
            cause=e,
        ) from e
