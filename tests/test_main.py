# =====================================================================================
# test/test_main.py
# fastapi의 엔트리포인트 테스트
# =====================================================================================

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

@pytest.fixture(scope="module")
def app() -> FastAPI:
    from festa_box.main import app
    print("==== fastapi test ====")
    return app

@pytest.fixture(scope="module")
def client(app):
    with TestClient(app) as c:
        yield c

def test_root(client):
    assert client.get("/")