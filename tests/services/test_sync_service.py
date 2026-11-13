# =====================================================================================
# tests/services/test_sync_service.py
# services/sync_service.py 테스트
# (INITIAL 연도 순서, 한도 초과 이월/연쇄 이월, WEEKLY 변경분 수정, 재시도/스킵/중단)
#
# 실제 TourAPI 대신 FakeTourApiClient 사용, DB는 db_session(테스트 DB)
# =====================================================================================

from datetime import date

import pytest
from sqlalchemy import func, select

from festa_box.core.config import get_settings
from festa_box.core.error_codes import ErrorCode, ErrorSource
from festa_box.models import Event, SyncJob, SyncQueue
from festa_box.models.enums import (
    ApprovalStatus,
    EventSource,
    SyncJobType,
    SyncQueueStatus,
    SyncStatus,
    SyncStep,
)
from festa_box.repositories import sync_repo
from festa_box.services.sync_service import (
    ERROR_ACTIONS,
    SYNC_LOCK_KEY,
    festival_years,
    run_sync,
)
from festa_box.tourapi.client import TourApiError
from festa_box.tourapi.schemas import FestivalItem, ImageItem, IntroItem, LdongItem

# 기준 날짜 (2026-11-10 화요일, 11-11 수요일)
TUESDAY = date(2026, 11, 10)
WEDNESDAY = date(2026, 11, 11)
THURSDAY = date(2026, 11, 12)

# 여러 연도를 오가는 동작(연도 사이 이월, 연도 스킵 등)을 확인할 때 쓰는 범위
# year_range=1 → 조회 연도 순서 2026 → 2027 → 2025
MULTI_YEAR = 1
YEARS = [2026, 2027, 2025]

# 배포 환경(.env.prod)의 SYNC_YEAR_RANGE → 2026 ±3년, 7개 연도
PROD_YEAR_RANGE = 3
PROD_YEARS = [2026, 2027, 2025, 2028, 2024, 2029, 2023]


def festival(content_id: str, year: int, **overrides) -> FestivalItem:
    """
    (content_id, year, **overrides) -> FestivalItem
    해당 연도 5월 1일 ~ 3일 행사 (지역 11-110)
    """
    fields = {
        "contentid": content_id,
        "title": f"축제 {content_id}",
        "eventstartdate": f"{year}0501",
        "eventenddate": f"{year}0503",
        "lDongRegnCd": "11",
        "lDongSignguCd": "110",
        "modifiedtime": f"{year}0101000000",
    }
    fields.update(overrides)
    return FestivalItem(**fields)


def region(sd: str, sgg: str) -> LdongItem:
    return LdongItem(
        lDongRegnCd=sd,
        lDongRegnNm=f"시도{sd}",
        lDongSignguCd=sgg,
        lDongSignguNm=f"구{sgg}",
    )


class FakeTourApiClient:
    """
    TourApiClient 대신 쓰는 가짜 클라이언트
    budget: 하루 호출 가능 횟수, 다 쓰면 TOUR_LIMIT_EXCEEDED (None이면 무제한)
    errors: {(메서드, 인자): [ErrorCode, ...]} 해당 호출에서 차례로 일으킬 에러
    """

    def __init__(self):
        self.regions = [region("11", "110")]
        self.festivals: dict[int, list[FestivalItem]] = {y: [] for y in YEARS}
        self.intros: dict[str, IntroItem] = {}
        self.images: dict[str, list[ImageItem]] = {}
        self.budget: int | None = None
        self.errors: dict[tuple[str, object], list[ErrorCode]] = {}
        self.calls: list[tuple[str, object]] = []       # 성공한 호출만 기록

    def _use(self, method: str, arg: object = None) -> None:
        errors = self.errors.get((method, arg))
        if errors:
            raise TourApiError(errors.pop(0), method, {})
        if self.budget is not None:
            if self.budget <= 0:
                raise TourApiError(ErrorCode.TOUR_LIMIT_EXCEEDED, method, {})
            self.budget -= 1
        self.calls.append((method, arg))

    def fetch_regions(self):
        self._use("fetch_regions")
        return list(self.regions)

    def search_festivals(self, year):
        self._use("search_festivals", year)
        return list(self.festivals.get(year, []))

    def fetch_intro(self, content_id):
        self._use("fetch_intro", content_id)
        return self.intros.get(content_id)

    def fetch_images(self, content_id):
        self._use("fetch_images", content_id)
        return list(self.images.get(content_id, []))


@pytest.fixture
def fake() -> FakeTourApiClient:
    """
    () -> FakeTourApiClient
    연도별 행사 A(2026), B(2027), C(2025)와 A의 상세/이미지를 가진 가짜 클라이언트
    """
    client = FakeTourApiClient()
    client.festivals = {
        2026: [festival("A", 2026)],
        2027: [festival("B", 2027)],
        2025: [festival("C", 2025)],
    }
    client.intros = {"A": IntroItem(contentid="A", eventplace="광장")}
    client.images = {
        "A": [
            ImageItem(contentid="A", originimgurl="a1", imgname="행사 포스터"),
            ImageItem(contentid="A", originimgurl="a2", imgname="현장 사진"),
        ]
    }
    return client


@pytest.fixture
def sync(db_session, fake):
    """
    (db_session, fake) -> (today, **options) -> SyncJob | None
    대기 없이(sleep 기록만) run_sync 실행하는 함수, 대기 시간은 sleeps에 기록
    year_range를 주지 않으면 .env.test의 SYNC_YEAR_RANGE(0, 올해만) 사용
    """
    sleeps: list[float] = []

    def run(today: date, **options):
        options.setdefault("sleep", sleeps.append)
        return run_sync(db_session, fake, today=today, **options)

    run.sleeps = sleeps
    return run


def events_by_id(db_session) -> dict[str, Event]:
    db_session.expire_all()
    return {e.content_id: e for e in db_session.scalars(select(Event))}


def calls_of(fake, method: str) -> list:
    return [arg for name, arg in fake.calls if name == method]


# ---- 순서와 에러 처리 방식 ----

def test_festival_years_order():
    assert festival_years(2026, PROD_YEAR_RANGE) == PROD_YEARS
    assert festival_years(2026, MULTI_YEAR) == YEARS
    assert festival_years(2026, 0) == [2026]


def test_test_env_year_range_is_zero():
    # 테스트/개발 환경은 한도를 아끼기 위해 올해만 동기화
    assert get_settings().sync_year_range == 0


def test_all_tourapi_codes_have_action():
    tour_codes = {code for code in ErrorCode if code.source == ErrorSource.TOURAPI}
    # TOUR_NON_JSON은 상황 이름이고 실제로는 resultCode로 매핑된 코드가 발생
    assert tour_codes - set(ERROR_ACTIONS) == {ErrorCode.TOUR_NON_JSON}


# ---- INITIAL ----

def test_initial_with_env_year_range_fetches_this_year_only(db_session, fake, sync):
    # year_range를 주지 않으면 .env.test 값(0) → 2026년만 조회
    job = sync(TUESDAY)

    assert job.job_type == SyncJobType.INITIAL
    assert job.status == SyncStatus.COMPLETED
    assert job.last_error_code is None
    assert job.finished_at is not None
    assert fake.calls == [
        ("fetch_regions", None),
        ("search_festivals", 2026),
        ("fetch_intro", "A"),
        ("fetch_images", "A"),
    ]

    events = events_by_id(db_session)
    assert set(events) == {"A"}
    a = events["A"]
    assert a.source == EventSource.TOURAPI
    assert a.approval_status == ApprovalStatus.APPROVED
    assert a.start_date == date(2026, 5, 1)
    assert a.info.eventplace == "광장"
    assert sorted((img.image_url, img.is_poster) for img in a.images) == [
        ("a1", True),
        ("a2", False),
    ]


def test_initial_with_prod_year_range_in_year_order(db_session, fake, sync):
    # 배포 환경 값(3) → 2026 → 2027 → 2025 → 2028 → 2024 → 2029 → 2023
    fake.festivals = {year: [festival(f"E{year}", year)] for year in PROD_YEARS}

    job = sync(TUESDAY, year_range=PROD_YEAR_RANGE)

    assert job.status == SyncStatus.COMPLETED
    assert calls_of(fake, "search_festivals") == PROD_YEARS
    assert set(events_by_id(db_session)) == {f"E{year}" for year in PROD_YEARS}
    # 상세/이미지는 연도 조회가 모두 끝난 뒤 처리
    assert [name for name, _ in fake.calls][-14:] == (
        ["fetch_intro"] * 7 + ["fetch_images"] * 7
    )


def test_initial_without_intro_and_images(db_session, fake, sync):
    fake.festivals[2026] = [festival("NOINFO", 2026)]

    sync(TUESDAY)

    event = events_by_id(db_session)["NOINFO"]
    assert event.info is None               # 상세 정보 없음
    assert event.images == []


def test_skips_while_another_run_holds_lock(db_session, db_engine, fake, sync):
    # 다른 프로세스가 실행 중인 상황: 다른 연결이 lock을 잡고 있음
    with db_engine.connect() as other:
        other.scalar(select(func.pg_advisory_lock(SYNC_LOCK_KEY)))
        try:
            assert sync(TUESDAY) is None
        finally:
            other.scalar(select(func.pg_advisory_unlock(SYNC_LOCK_KEY)))
    assert fake.calls == []


def test_lock_released_after_run(db_session, db_engine, fake, sync):
    sync(TUESDAY)

    with db_engine.connect() as other:
        assert other.scalar(select(func.pg_try_advisory_lock(SYNC_LOCK_KEY)))
        other.scalar(select(func.pg_advisory_unlock(SYNC_LOCK_KEY)))


def test_stale_running_job_is_resumed(db_session, fake, sync):
    # 프로세스가 FESTIVAL 2027년 조회 중에 죽어서 RUNNING으로 남은 작업
    sync_repo.create_job(db_session, SyncJobType.INITIAL)
    stale = sync_repo.get_running(db_session)
    sync_repo.update_job(db_session, stale, step=SyncStep.FESTIVAL, next_year=2027)
    db_session.commit()

    job = sync(TUESDAY, year_range=MULTI_YEAR)

    assert job.sync_id == stale.sync_id
    assert job.status == SyncStatus.COMPLETED
    assert calls_of(fake, "search_festivals") == [2027, 2025]


def test_nothing_to_do_on_non_wednesday(db_session, fake, sync):
    sync(TUESDAY)
    fake.calls.clear()

    assert sync(THURSDAY) is None
    assert fake.calls == []


# ---- 이월 ----

def test_deferred_resumes_next_day_and_chains(db_session, fake, sync):
    # 1일차: 지역 + 2026년까지만 성공, 2027년 조회에서 한도 초과
    fake.budget = 2
    job = sync(TUESDAY, year_range=MULTI_YEAR)

    assert job.status == SyncStatus.DEFERRED
    assert (job.step, job.next_year) == (SyncStep.FESTIVAL, 2027)
    assert job.next_run_date == WEDNESDAY
    assert job.last_error_code == ErrorCode.TOUR_LIMIT_EXCEEDED.code
    assert set(events_by_id(db_session)) == {"A"}

    # 같은 날 다시 실행해도 이월 날짜 전이라 아무것도 안 함
    fake.budget = 100
    assert sync(TUESDAY, year_range=MULTI_YEAR) is None

    # 2일차: 2027, 2025년 조회 + 상세 2건 성공 후 다시 한도 초과 (연쇄 이월)
    fake.budget = 4
    resumed = sync(WEDNESDAY, year_range=MULTI_YEAR)

    assert resumed.sync_id == job.sync_id   # 새 작업이 아니라 같은 작업을 이어서 실행
    assert resumed.status == SyncStatus.DEFERRED
    assert resumed.step == SyncStep.INTRO
    assert resumed.next_run_date == THURSDAY
    assert set(events_by_id(db_session)) == {"A", "B", "C"}

    # 3일차: 남은 상세 1건과 이미지 3건 처리 후 완료
    fake.budget = 100
    finished = sync(THURSDAY, year_range=MULTI_YEAR)

    assert finished.sync_id == job.sync_id
    assert finished.status == SyncStatus.COMPLETED
    assert finished.last_error_code is None
    # 성공한 호출이 중복 없이 한 번씩만 일어났는지 (이미 끝낸 연도/항목은 다시 안 함)
    assert calls_of(fake, "search_festivals") == YEARS
    assert calls_of(fake, "fetch_intro") == ["A", "B", "C"]
    assert calls_of(fake, "fetch_images") == ["A", "B", "C"]
    assert events_by_id(db_session)["A"].info.eventplace == "광장"


def test_deferred_during_images_keeps_pending(db_session, fake, sync):
    fake.budget = 1 + 3 + 3 + 1     # 지역, 연도 3개, 상세 3, 이미지 1
    job = sync(TUESDAY, year_range=MULTI_YEAR)

    assert (job.status, job.step) == (SyncStatus.DEFERRED, SyncStep.IMAGE)
    pending = sync_repo.list_pending(db_session, job.sync_id, SyncStep.IMAGE)
    assert [item.content_id for item in pending] == ["B", "C"]


# ---- WEEKLY ----

def test_weekly_updates_only_changed_and_keeps_approval(db_session, fake, sync):
    sync(TUESDAY, year_range=MULTI_YEAR)
    a = events_by_id(db_session)["A"]
    a.approval_status = ApprovalStatus.REJECTED
    a.reject_reason = "중복"
    db_session.commit()

    # A는 수정됨, B/C는 그대로, D는 새로 추가
    fake.festivals[2026] = [
        festival("A", 2026, title="새 제목", modifiedtime="20261105120000"),
        festival("D", 2026),
    ]
    fake.intros["A"] = IntroItem(contentid="A", eventplace="공원")
    fake.images["A"] = [ImageItem(contentid="A", originimgurl="a3", imgname=None)]
    fake.calls.clear()

    job = sync(WEDNESDAY, year_range=MULTI_YEAR)

    assert (job.job_type, job.status) == (SyncJobType.WEEKLY, SyncStatus.COMPLETED)
    assert calls_of(fake, "search_festivals") == YEARS
    assert calls_of(fake, "fetch_intro") == ["A", "D"]      # 바뀐 것과 새것만
    events = events_by_id(db_session)
    a = events["A"]
    assert a.title == "새 제목"
    assert (a.approval_status, a.reject_reason) == (ApprovalStatus.REJECTED, "중복")
    assert a.info.eventplace == "공원"
    assert [img.image_url for img in a.images] == ["a3"]
    assert events["D"].approval_status == ApprovalStatus.APPROVED
    assert events["B"].title == "축제 B"


def test_weekly_runs_once_per_day(db_session, fake, sync):
    sync(TUESDAY)
    assert sync(WEDNESDAY).job_type == SyncJobType.WEEKLY
    assert sync(WEDNESDAY) is None


def test_user_event_not_touched(db_session, fake, sync):
    sync(TUESDAY)
    user_event = Event(
        source=EventSource.USER,
        approval_status=ApprovalStatus.PENDING,
        title="사용자 이벤트",
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 1),
        lDongRegnCd="11",
        lDongSignguCd="110",
    )
    db_session.add(user_event)
    db_session.commit()

    sync(WEDNESDAY)

    db_session.refresh(user_event)
    assert (user_event.title, user_event.content_id) == ("사용자 이벤트", None)


# ---- 재시도 / 스킵 ----

def test_retry_with_backoff_then_success(db_session, fake, sync):
    fake.errors[("fetch_intro", "A")] = [
        ErrorCode.TOUR_HTTP_5XX,
        ErrorCode.TOUR_CONN_TIMEOUT,
    ]

    job = sync(TUESDAY)

    assert job.status == SyncStatus.COMPLETED
    assert sync.sleeps == [1.0, 2.0]
    item = db_session.scalar(
        select(SyncQueue).where(
            SyncQueue.content_id == "A", SyncQueue.step == SyncStep.INTRO
        )
    )
    assert (item.status, item.retry_count) == (SyncQueueStatus.DONE, 2)


def test_retry_exhausted_marks_failed_and_next_job_retries(db_session, fake, sync):
    fake.errors[("fetch_intro", "A")] = [ErrorCode.TOUR_HTTP_5XX] * 4

    job = sync(TUESDAY)

    assert job.status == SyncStatus.COMPLETED
    assert job.last_error_code == ErrorCode.SYNC_PARTIAL_FAILURE.code
    assert sync.sleeps == [1.0, 2.0, 4.0]
    failed = db_session.scalar(
        select(SyncQueue).where(SyncQueue.status == SyncQueueStatus.FAILED)
    )
    assert (failed.content_id, failed.step, failed.retry_count) == (
        "A",
        SyncStep.INTRO,
        3,
    )
    assert events_by_id(db_session)["A"].info is None

    # 다음 실행(WEEKLY)은 A가 안 바뀌었어도 실패했던 상세 조회를 이어받아 다시 시도
    fake.calls.clear()
    weekly = sync(WEDNESDAY)

    assert weekly.last_error_code is None
    assert calls_of(fake, "fetch_intro") == ["A"]
    assert events_by_id(db_session)["A"].info.eventplace == "광장"


def test_skip_code_is_not_retried(db_session, fake, sync):
    fake.errors[("search_festivals", 2027)] = [ErrorCode.TOUR_INVALID_PARAM]

    job = sync(TUESDAY, year_range=MULTI_YEAR)

    assert job.status == SyncStatus.COMPLETED
    assert job.last_error_code == ErrorCode.SYNC_PARTIAL_FAILURE.code
    assert sync.sleeps == []
    assert set(events_by_id(db_session)) == {"A", "C"}


def test_invalid_items_skipped(db_session, fake, sync):
    fake.festivals[2026] = [
        festival("A", 2026),
        festival("BAD", 2026, eventstartdate="20260503", eventenddate="20260501"),
        festival("NOREGION", 2026, lDongRegnCd="99", lDongSignguCd="999"),
    ]

    job = sync(TUESDAY)

    assert job.status == SyncStatus.COMPLETED
    assert set(events_by_id(db_session)) == {"A"}
    # 이번 실행에서 이미 지역을 받았으므로 지역 재동기화는 하지 않음
    assert calls_of(fake, "fetch_regions") == [None]


def test_unknown_region_resyncs_regions_once(db_session, fake, sync):
    # 1일차: 지역만 받고 2026년 조회에서 한도 초과
    fake.budget = 1
    sync(TUESDAY)

    # 2일차: 그사이 새 지역(26-260)이 생김, 이어서 실행하면 지역을 다시 받아 저장
    fake.budget = None
    fake.regions.append(region("26", "260"))
    fake.festivals[2026] = [
        festival("BUSAN", 2026, lDongRegnCd="26", lDongSignguCd="260"),
        festival("NOREGION", 2026, lDongRegnCd="99", lDongSignguCd="999"),
    ]

    job = sync(WEDNESDAY)

    assert job.status == SyncStatus.COMPLETED
    assert calls_of(fake, "fetch_regions") == [None, None]
    assert set(events_by_id(db_session)) == {"BUSAN"}


def test_duplicate_image_urls(db_session, fake, sync):
    fake.images["A"] = [
        ImageItem(contentid="A", originimgurl="same", imgname="포스터"),
        ImageItem(contentid="A", originimgurl="same", imgname="포스터"),
    ]

    sync(TUESDAY)

    assert [img.image_url for img in events_by_id(db_session)["A"].images] == ["same"]


# ---- 중단 / 실패 ----

def test_abort_on_key_error_then_initial_again(db_session, fake, sync):
    fake.errors[("search_festivals", 2027)] = [ErrorCode.TOUR_KEY_NOT_REGISTERED]

    job = sync(TUESDAY, year_range=MULTI_YEAR)

    assert job.status == SyncStatus.ABORTED
    assert job.last_error_code == ErrorCode.TOUR_KEY_NOT_REGISTERED.code
    assert set(events_by_id(db_session)) == {"A"}

    # 키 문제를 고친 뒤 다음 실행은 요일과 상관없이 INITIAL을 다시 실행
    retry = sync(THURSDAY, year_range=MULTI_YEAR)

    assert retry.job_type == SyncJobType.INITIAL
    assert retry.status == SyncStatus.COMPLETED
    assert set(events_by_id(db_session)) == {"A", "B", "C"}
    # 중단된 작업이 남긴 A의 상세/이미지 조회도 이어받아 처리
    assert events_by_id(db_session)["A"].info.eventplace == "광장"


def test_region_failure_without_regions_aborts(db_session, fake, sync):
    fake.errors[("fetch_regions", None)] = [ErrorCode.TOUR_INVALID_PARAM]

    job = sync(TUESDAY)

    assert job.status == SyncStatus.ABORTED
    assert fake.calls == []


def test_unexpected_error_fails_job(db_session, fake, sync, monkeypatch):
    def broken(year):
        raise RuntimeError("bug")

    monkeypatch.setattr(fake, "search_festivals", broken)

    job = sync(TUESDAY)

    assert job.status == SyncStatus.FAILED
    assert job.last_error_code == ErrorCode.INTERNAL_ERROR.code
    assert sync_repo.get_running(db_session) is None


def test_jobs_are_recorded(db_session, fake, sync):
    sync(TUESDAY)
    sync(WEDNESDAY)

    jobs = db_session.scalars(select(SyncJob).order_by(SyncJob.started_at)).all()
    assert [j.job_type for j in jobs] == [SyncJobType.INITIAL, SyncJobType.WEEKLY]
