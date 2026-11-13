# =====================================================================================
# tests/tourapi/conftest.py
# TourAPI 테스트 공용 fixture (저장한 실제 응답 읽기, 실제 호출 없는 클라이언트 생성)
#
# 고정값은 scripts/fetch_tourapi_fixtures.py로 저장한 tests/fixtures/tourapi/*.json
# =====================================================================================

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from festa_box.tourapi.client import TourApiClient

# 저장한 TourAPI 응답 폴더
FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "tourapi"


@pytest.fixture
def load_fixture() -> Callable[[str], str]:
    """
    () -> (name) -> str
    tests/fixtures/tourapi/{name}.json 원본 응답 문자열을 읽는 함수
    """
    def load(name: str) -> str:
        return (FIXTURE_DIR / f"{name}.json").read_text(encoding="utf-8")
    return load


@pytest.fixture
def fixture_items(load_fixture) -> Callable[[str], list[dict[str, Any]]]:
    """
    (load_fixture) -> (name) -> list[dict]
    저장한 정상 응답의 원본 항목 목록을 꺼내는 함수
    """
    def items(name: str) -> list[dict[str, Any]]:
        return json.loads(load_fixture(name))["response"]["body"]["items"]["item"]
    return items


@pytest.fixture
def make_client() -> Callable[..., TourApiClient]:
    """
    () -> (handler, **kwargs) -> TourApiClient
    handler(request) -> httpx.Response로 응답하는 가짜 transport를 쓴 클라이언트 생성
    만든 클라이언트는 테스트가 끝나면 닫음
    """
    clients: list[TourApiClient] = []

    def make(handler: Callable[[httpx.Request], httpx.Response], **kwargs):
        kwargs.setdefault("service_key", "test-key")
        client = TourApiClient(transport=httpx.MockTransport(handler), **kwargs)
        clients.append(client)
        return client

    yield make
    for client in clients:
        client.close()
