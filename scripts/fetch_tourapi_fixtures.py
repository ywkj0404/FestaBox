# =====================================================================================
# scripts/fetch_tourapi_fixtures.py
# TourAPI를 실제로 호출해서 원본 응답을 테스트용 고정값 파일로 저장
# 일일 한도를 아끼기 위해 numOfRows를 작게 두고, 실행 한 번에 약 6회 호출
#
# 실행: uv run python scripts/fetch_tourapi_fixtures.py (APP_ENV=dev, .env.dev의 키 사용)
# 저장 위치: tests/fixtures/tourapi/ (tests/tourapi/의 테스트에서 사용)
# =====================================================================================

import json
from datetime import date

from festa_box.core.config import ROOT_DIR
from festa_box.tourapi.client import TourApiClient, create_tourapi_client
from festa_box.tourapi.schemas import (
    DetailImageParams,
    DetailIntroParams,
    LdongCodeParams,
    SearchFestivalParams,
    TourApiCommonParams,
)

# 고정값 저장 폴더
FIXTURE_DIR = ROOT_DIR / "tests" / "fixtures" / "tourapi"

# 한 번에 받을 항목 수 (한도 절약)
NUM_OF_ROWS = 5


def save(client: TourApiClient, name: str, endpoint: str, params) -> str:
    """
    (client, name, endpoint, params) -> str
    요청 원본 응답을 {name}.json으로 저장하고 본문 반환
    """
    res = client.request(endpoint, params)
    # 응답에 서비스키가 들어 있지 않지만 혹시 몰라 가림
    text = res.text.replace(client.service_key, "***")
    (FIXTURE_DIR / f"{name}.json").write_text(text, encoding="utf-8")
    print(f"{name}.json  HTTP {res.status_code}  {len(text)} bytes")
    return text


def main() -> None:
    """
    각 endpoint의 정상 응답, 데이터 없음, 에러 응답을 저장
    """
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    year = date.today().year

    with create_tourapi_client(num_of_rows=NUM_OF_ROWS) as client:
        common = {"serviceKey": client.service_key, "numOfRows": NUM_OF_ROWS}

        # ---- 정상 응답 ----
        save(client, "ldong_code", "ldongCode2", LdongCodeParams(**common))
        festivals = save(
            client,
            "search_festival",
            "searchFestival2",
            SearchFestivalParams(
                **common, eventStartDate=f"{year}0101", eventEndDate=f"{year}1231"
            ),
        )
        # 상세 조회에 쓸 contentid는 방금 받은 행사 목록의 첫 항목에서 꺼냄
        items = json.loads(festivals)["response"]["body"]["items"]["item"]
        content_id = str(items[0]["contentid"])
        save(
            client,
            "detail_intro",
            "detailIntro2",
            DetailIntroParams(**common, contentId=content_id),
        )
        save(
            client,
            "detail_image",
            "detailImage2",
            DetailImageParams(**common, contentId=content_id),
        )

        # ---- 데이터 없음 (없는 contentId) ----
        save(
            client,
            "no_data",
            "detailIntro2",
            DetailIntroParams(**common, contentId="0"),
        )

        # ---- 에러: 필수 파라미터 누락 (eventStartDate 없이 searchFestival2) ----
        save(
            client,
            "error_missing_param",
            "searchFestival2",
            TourApiCommonParams(**common),
        )

    # ---- 에러: 등록되지 않은 키 (한도를 쓰지 않음) ----
    with TourApiClient("INVALID_KEY", num_of_rows=1) as fake:
        save(fake, "error_invalid_key", "ldongCode2", LdongCodeParams(serviceKey="X"))

    print(f"저장 완료: {FIXTURE_DIR}")


if __name__ == "__main__":
    main()
