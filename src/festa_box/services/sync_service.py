# =====================================================================================
# festa_box/services/sync_service.py
# TourAPI → DB 동기화 (REGION → FESTIVAL → INTRO → IMAGE)
# - 새 contentid는 추가, modifiedtime이 바뀐 이벤트만 TourAPI 값으로 덮어씀
#   (승인 상태, 거절 사유, 검토 시각은 서버가 관리하므로 유지)
# - TourAPI 에러는 재시도 / 스킵 / 이월(한도 초과) / 중단으로 나눠 처리
# - 이월되면 진행 위치(step, next_year, SyncQueue)를 저장하고 다음 날 이어서 실행
#
# main.py(기동 시), scripts/run_sync.py에서 사용
# =====================================================================================

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from festa_box.core.config import get_settings
from festa_box.core.error_codes import ErrorCode
from festa_box.core.errors import AppError
from festa_box.db.session import get_sessionmaker
from festa_box.models import Event, SyncJob
from festa_box.models.enums import (
    EventSource,
    SyncJobType,
    SyncQueueStatus,
    SyncStatus,
    SyncStep,
)
from festa_box.repositories import event_repo, region_repo, sync_repo
from festa_box.schemas.event import today_kst
from festa_box.tourapi import mapper
from festa_box.tourapi.client import TourApiClient, TourApiError, create_tourapi_client
from festa_box.tourapi.schemas import FestivalItem

logger = logging.getLogger(__name__)

# 수요일 (date.weekday() 기준), WEEKLY 동기화 요일
WEEKLY_WEEKDAY = 2

# 한 번에 꺼내 처리할 SyncQueue 항목 수
QUEUE_BATCH_SIZE = 100

# 동기화 실행 중 표시용 advisory lock 키 (임의의 고정 정수, "fest")
SYNC_LOCK_KEY = 0x66657374


class SyncAction(StrEnum):
    """
    TourAPI 에러를 만났을 때의 처리 방식 (README Error 섹션 처리 방식 범례)
    """
    RETRY = "RETRY"     # 지수 백오프로 재시도, 끝내 실패하면 해당 건 스킵
    SKIP = "SKIP"       # 해당 건만 건너뛰고 로그
    DEFER = "DEFER"     # 진행 위치 저장 후 다음 날 이어서 실행
    ABORT = "ABORT"     # 작업 전체 중단, 관리자 확인 필요


# TourAPI 내부 코드 → 처리 방식 (README Error 섹션 1, 2번 표)
ERROR_ACTIONS: dict[ErrorCode, SyncAction] = {
    ErrorCode.TOUR_APPLICATION_ERROR: SyncAction.RETRY,
    ErrorCode.TOUR_DB_ERROR: SyncAction.RETRY,
    ErrorCode.TOUR_HTTP_ERROR: SyncAction.RETRY,
    ErrorCode.TOUR_TIMEOUT: SyncAction.RETRY,
    ErrorCode.TOUR_UNKNOWN: SyncAction.RETRY,
    ErrorCode.TOUR_CONN_TIMEOUT: SyncAction.RETRY,
    ErrorCode.TOUR_CONN_FAILED: SyncAction.RETRY,
    ErrorCode.TOUR_HTTP_5XX: SyncAction.RETRY,
    ErrorCode.TOUR_PARSE_ERROR: SyncAction.RETRY,
    ErrorCode.TOUR_INVALID_PARAM: SyncAction.SKIP,
    ErrorCode.TOUR_MISSING_PARAM: SyncAction.SKIP,
    ErrorCode.TOUR_SCHEMA_ERROR: SyncAction.SKIP,
    ErrorCode.TOUR_ITEM_INVALID: SyncAction.SKIP,
    ErrorCode.TOUR_ITEM_DATE_RANGE: SyncAction.SKIP,
    ErrorCode.TOUR_REGION_UNKNOWN: SyncAction.SKIP,
    ErrorCode.TOUR_KEY_TEMP_DISABLED: SyncAction.DEFER,
    ErrorCode.TOUR_LIMIT_EXCEEDED: SyncAction.DEFER,
    ErrorCode.TOUR_SERVICE_NOT_FOUND: SyncAction.ABORT,
    ErrorCode.TOUR_ACCESS_DENIED: SyncAction.ABORT,
    ErrorCode.TOUR_KEY_NOT_REGISTERED: SyncAction.ABORT,
    ErrorCode.TOUR_KEY_EXPIRED: SyncAction.ABORT,
    ErrorCode.TOUR_IP_NOT_ALLOWED: SyncAction.ABORT,
    ErrorCode.TOUR_UNSIGNED_CALL: SyncAction.ABORT,
    ErrorCode.TOUR_HTTP_4XX: SyncAction.ABORT,
}


def action_for(code: ErrorCode) -> SyncAction:
    """
    (code) -> SyncAction
    에러 코드의 처리 방식, 표에 없는 코드는 일시적 오류로 보고 RETRY
    """
    return ERROR_ACTIONS.get(code, SyncAction.RETRY)


def festival_years(base_year: int, year_range: int) -> list[int]:
    """
    (base_year, year_range) -> list[int]
    조회 연도 순서: 기준 연도 → +1 → -1 → +2 → -2 ... → +range → -range
    가까운 연도부터 채워서 중간에 이월돼도 쓸모 있는 데이터부터 확보
    """
    years = [base_year]
    for offset in range(1, year_range + 1):
        years += [base_year + offset, base_year - offset]
    return years


class SyncSkip(Exception):
    """
    재시도 후에도 실패했거나 스킵 대상인 에러, 해당 건만 건너뜀
    """
    def __init__(self, error: TourApiError, retries: int):
        super().__init__(str(error))
        self.error = error          # 원인 TourAPI 에러
        self.retries = retries      # 실제 재시도한 횟수


class SyncDefer(Exception):
    """
    일일 한도 초과 등으로 다음 날로 이월해야 하는 에러
    """
    def __init__(self, error: TourApiError):
        super().__init__(str(error))
        self.error = error


class SyncAbort(Exception):
    """
    키/권한 문제 등 작업 전체를 중단해야 하는 에러
    """
    def __init__(self, error: AppError):
        super().__init__(str(error))
        self.error = error


class SyncService:
    """
    동기화 작업(SyncJob) 하나를 job.step부터 끝까지 실행
    이월(DEFERRED)됐던 작업도 저장된 step, next_year, SyncQueue로 이어서 실행
    예) SyncService(db, client, today=today_kst(), year_range=3).run(job)
    """
    db: Session
    client: TourApiClient
    today: date                     # KST 기준 오늘 (조회 연도, 이월 날짜 계산)
    year_range: int                 # 조회 연도 범위 (오늘 연도 ±N)
    max_retries: int                # 재시도 최대 횟수
    backoff_seconds: float          # 첫 재시도 대기 시간 (이후 2배씩)

    def __init__(
        self,
        db: Session,
        client: TourApiClient,
        *,
        today: date,
        year_range: int,
        max_retries: int = 3,
        backoff_seconds: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.db = db
        self.client = client
        self.today = today
        self.year_range = year_range
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self._sleep = sleep                 # 테스트에서 대기 없이 실행하도록 교체
        self._job: SyncJob | None = None
        self._region_codes: set[tuple[str, str]] | None = None
        self._regions_synced = False        # 이번 실행에서 지역을 받아왔는지
        self._partial = False               # 스킵한 연도/단계가 있는지

    # ---- 실행 ----

    def run(self, job: SyncJob) -> SyncJob:
        """
        (job) -> SyncJob
        job.step부터 남은 단계를 실행하고 결과 상태(COMPLETED, DEFERRED, ABORTED,
        FAILED)를 저장한 job 반환
        """
        self._job = job
        logger.info("동기화 시작: %s %s (step=%s)", job.job_type, job.sync_id, job.step)

        try:
            if job.step == SyncStep.REGION:
                self._sync_regions()
                self._set_step(SyncStep.FESTIVAL)
            if job.step == SyncStep.FESTIVAL:
                self._sync_festivals()
                self._set_step(SyncStep.INTRO)
            if job.step == SyncStep.INTRO:
                self._process_queue(SyncStep.INTRO)
                self._set_step(SyncStep.IMAGE)
            if job.step == SyncStep.IMAGE:
                self._process_queue(SyncStep.IMAGE)
            self._complete()
        except SyncDefer as e:
            self._defer(e.error)
        except SyncAbort as e:
            self._abort(e.error)
        except Exception as e:
            self._fail(e)
        return job

    # ---- 단계별 처리 ----

    def _sync_regions(self) -> bool:
        """
        () -> bool
        ldongCode2로 지역 전체 upsert, 받아오지 못하면 False
        지역이 하나도 없는데 실패하면 이벤트를 저장할 수 없으므로 중단
        """
        try:
            items, _ = self._call(self.client.fetch_regions)
        except SyncSkip as e:
            if not region_repo.list_codes(self.db):
                raise SyncAbort(e.error) from e
            self._log_skip(e.error, "지역 동기화 실패, 기존 지역으로 계속 진행")
            self._partial = True
            return False

        region_repo.upsert_many(self.db, [mapper.to_region(item) for item in items])
        self.db.commit()
        self._region_codes = region_repo.list_codes(self.db)
        self._regions_synced = True
        return True

    def _sync_festivals(self) -> None:
        """
        조회 연도 순서대로 searchFestival2를 호출해 이벤트 추가/수정
        한 연도가 끝날 때마다 다음 연도를 job.next_year에 저장 (이월 시 이어서 조회)
        """
        job = self._job
        years = festival_years(self.today.year, self.year_range)
        start = years.index(job.next_year) if job.next_year in years else 0

        for index in range(start, len(years)):
            year = years[index]
            sync_repo.update_job(self.db, job, next_year=year)
            self.db.commit()

            try:
                items, _ = self._call(self.client.search_festivals, year)
            except SyncSkip as e:
                self._log_skip(e.error, f"{year}년 행사 조회 실패, 다음 연도로 진행")
                self._partial = True
            else:
                saved = self._save_festivals(items)
                logger.info("%d년 행사 %d건 중 %d건 추가/수정", year, len(items), saved)

            next_year = years[index + 1] if index + 1 < len(years) else None
            sync_repo.update_job(self.db, job, next_year=next_year)
            self.db.commit()

    def _save_festivals(self, items: list[FestivalItem]) -> int:
        """
        (items) -> int
        행사 목록을 이벤트로 저장하고 상세/이미지 조회 큐에 추가, 저장한 건수 반환
        지역 코드가 없으면 지역을 한 번 다시 받아온 뒤 재시도, 그래도 없으면 스킵
        """
        converted: dict[str, tuple[FestivalItem, dict[str, Any]]] = {}
        for item in items:
            try:
                converted[item.contentid] = (item, mapper.festival_fields(item))
            except AppError as e:
                logger.warning("%s 항목 스킵: %s", e.code, e.message)

        existing = event_repo.get_by_content_ids(self.db, list(converted))
        saved = 0
        unknown_region: list[str] = []

        for content_id, (item, fields) in converted.items():
            if not self._has_region(fields):
                unknown_region.append(content_id)
                continue
            saved += self._upsert_festival(item, fields, existing.get(content_id))

        # 새로 생긴 지역일 수 있으므로 이번 실행에서 아직 안 받았으면 지역 재동기화
        if unknown_region and not self._regions_synced:
            self._sync_regions()
        for content_id in unknown_region:
            item, fields = converted[content_id]
            if self._has_region(fields):
                saved += self._upsert_festival(item, fields, existing.get(content_id))
            else:
                logger.warning(
                    "%s 항목 스킵: 지역 코드 (%s, %s)가 없음 (contentid=%s)",
                    ErrorCode.TOUR_REGION_UNKNOWN.code,
                    fields["lDongRegnCd"],
                    fields["lDongSignguCd"],
                    content_id,
                )

        self.db.commit()
        return saved

    def _upsert_festival(
        self, item: FestivalItem, fields: dict[str, Any], event: Event | None
    ) -> int:
        """
        (item, fields, event) -> int
        새 이벤트면 추가, modifiedtime이 더 최신이면 내용 필드만 덮어씀
        추가/수정했으면 INTRO, IMAGE 큐에 넣고 1, 바뀐 게 없으면 0 반환
        """
        if event is not None:
            if event.source != EventSource.TOURAPI:
                return 0
            if event.modified_time and fields["modified_time"] <= event.modified_time:
                return 0

        try:
            # 항목 하나의 DB 오류가 같은 연도의 다른 항목에 영향을 주지 않도록 savepoint
            with self.db.begin_nested():
                if event is None:
                    event_repo.add(self.db, mapper.to_event(item))
                else:
                    event_repo.update_fields(self.db, event, fields)
                for step in (SyncStep.INTRO, SyncStep.IMAGE):
                    sync_repo.enqueue(self.db, self._job.sync_id, item.contentid, step)
        except IntegrityError as e:
            logger.warning(
                "%s 항목 스킵 (contentid=%s): %s",
                ErrorCode.DB_INTEGRITY_ERROR.code,
                item.contentid,
                e.orig,
            )
            return 0
        return 1

    def _process_queue(self, step: SyncStep) -> None:
        """
        (step) -> None
        INTRO/IMAGE 큐의 PENDING 항목을 하나씩 조회해 저장, 항목마다 commit
        이월되면 남은 항목은 PENDING으로 남아 다음 실행에서 이어서 처리
        """
        fetch = (
            self.client.fetch_intro if step == SyncStep.INTRO
            else self.client.fetch_images
        )

        while items := sync_repo.list_pending(
            self.db, self._job.sync_id, step, QUEUE_BATCH_SIZE
        ):
            for item in items:
                event = event_repo.get_by_content_id(self.db, item.content_id)
                if event is None:
                    # 큐에 넣은 뒤 이벤트가 사라진 경우
                    sync_repo.update_item(self.db, item, SyncQueueStatus.DONE)
                    self.db.commit()
                    continue

                try:
                    result, retries = self._call(fetch, item.content_id)
                except SyncSkip as e:
                    self._log_skip(
                        e.error, f"{step} 조회 실패 (contentid={item.content_id})"
                    )
                    sync_repo.update_item(
                        self.db, item, SyncQueueStatus.FAILED, e.retries
                    )
                    self.db.commit()
                    continue

                if step == SyncStep.INTRO:
                    if result is not None:
                        event_repo.upsert_info(
                            self.db, event.event_id, mapper.intro_fields(result)
                        )
                else:
                    images = self._images(result)
                    event_repo.replace_images(self.db, event.event_id, images)
                sync_repo.update_item(self.db, item, SyncQueueStatus.DONE, retries)
                self.db.commit()

    @staticmethod
    def _images(items: list) -> list:
        """
        (items) -> list[EventImage]
        이미지 항목을 EventImage로 변환, 같은 URL은 하나만 (UNIQUE 제약)
        sort_order는 TourAPI 응답 순서
        """
        unique = {item.originimgurl: item for item in items}
        return [
            mapper.to_event_image(item, order)
            for order, item in enumerate(unique.values())
        ]

    # ---- TourAPI 호출과 에러 처리 ----

    def _call[T](self, fn: Callable[..., T], *args: Any) -> tuple[T, int]:
        """
        (fn, *args) -> (결과, 재시도 횟수)
        TourAPI 호출, 에러 코드의 처리 방식에 따라
        RETRY는 지수 백오프로 max_retries번까지 재시도 후 SyncSkip,
        SKIP은 SyncSkip, DEFER는 SyncDefer, ABORT는 SyncAbort
        """
        retries = 0
        while True:
            try:
                return fn(*args), retries
            except TourApiError as e:
                action = action_for(e.error_code)
                if action == SyncAction.RETRY and retries < self.max_retries:
                    delay = self.backoff_seconds * 2**retries
                    logger.warning("%s, %.1f초 후 재시도 (%d회)", e, delay, retries + 1)
                    self._sleep(delay)
                    retries += 1
                    continue
                if action in (SyncAction.RETRY, SyncAction.SKIP):
                    raise SyncSkip(e, retries) from e
                if action == SyncAction.DEFER:
                    raise SyncDefer(e) from e
                raise SyncAbort(e) from e

    def _has_region(self, fields: dict[str, Any]) -> bool:
        """
        (fields) -> bool
        이벤트의 지역 코드가 Region에 있는지 (코드 목록은 처음 한 번만 조회)
        """
        if self._region_codes is None:
            self._region_codes = region_repo.list_codes(self.db)
        return (fields["lDongRegnCd"], fields["lDongSignguCd"]) in self._region_codes

    @staticmethod
    def _log_skip(error: AppError, message: str) -> None:
        logger.warning("%s: %s (%s)", message, error.code, error.message)

    # ---- 작업 상태 저장 ----

    def _set_step(self, step: SyncStep) -> None:
        sync_repo.update_job(self.db, self._job, step=step)
        self.db.commit()

    def _complete(self) -> None:
        """
        모든 단계 완료, 실패/스킵한 항목이 있으면 last_error_code = SYNC_PARTIAL_FAILURE
        """
        job = self._job
        partial = self._partial or sync_repo.has_failed(self.db, job.sync_id)
        sync_repo.update_job(
            self.db,
            job,
            status=SyncStatus.COMPLETED,
            next_year=None,
            next_run_date=None,
            finished_at=datetime.now(UTC),
            last_error_code=ErrorCode.SYNC_PARTIAL_FAILURE.code if partial else None,
        )
        self.db.commit()
        logger.info("동기화 완료: %s (부분 실패: %s)", job.sync_id, partial)

    def _defer(self, error: TourApiError) -> None:
        """
        한도 초과 등으로 다음 날 이어서 실행하도록 이월 (진행 위치는 이미 저장됨)
        """
        self.db.rollback()
        job = self._job
        sync_repo.update_job(
            self.db,
            job,
            status=SyncStatus.DEFERRED,
            next_run_date=self.today + timedelta(days=1),
            last_error_code=error.code,
        )
        self.db.commit()
        logger.info(
            "%s: %s 단계에서 %s로 이월 (원인: %s)",
            ErrorCode.SYNC_DEFERRED.code,
            job.step,
            job.next_run_date,
            error.code,
        )

    def _abort(self, error: AppError) -> None:
        """
        키/권한 문제로 작업 중단, 관리자 확인이 필요하므로 CRITICAL 로그
        """
        self.db.rollback()
        sync_repo.update_job(
            self.db,
            self._job,
            status=SyncStatus.ABORTED,
            finished_at=datetime.now(UTC),
            last_error_code=error.code,
        )
        self.db.commit()
        logger.critical(
            "%s: 관리자 확인 필요 - %s", ErrorCode.SYNC_ABORTED.code, error
        )

    def _fail(self, exc: Exception) -> None:
        """
        TourAPI 외의 예상하지 못한 예외 (DB 오류, 코드 버그 등)로 작업 실패
        DB가 응답하지 않으면 상태 저장도 실패할 수 있으므로 로그만 남김
        """
        logger.exception("동기화 실패: %s", self._job.sync_id)
        code = exc.code if isinstance(exc, AppError) else ErrorCode.INTERNAL_ERROR.code
        try:
            self.db.rollback()
            sync_repo.update_job(
                self.db,
                self._job,
                status=SyncStatus.FAILED,
                finished_at=datetime.now(UTC),
                last_error_code=code,
            )
            self.db.commit()
        except Exception:
            logger.exception("동기화 실패 상태 저장 실패: %s", self._job.sync_id)


# ---- 실행할 작업 결정 ----

def needs_initial(db: Session) -> bool:
    """
    (db) -> bool
    이벤트가 하나도 없거나, 마지막 INITIAL 작업이 중단/실패로 끝났으면 INITIAL 필요
    """
    if not event_repo.has_any(db):
        return True
    latest = sync_repo.get_latest(db)
    return (
        latest is not None
        and latest.job_type == SyncJobType.INITIAL
        and latest.status in (SyncStatus.ABORTED, SyncStatus.FAILED)
    )


def start_job(db: Session, job_type: SyncJobType) -> SyncJob:
    """
    (db, job_type) -> SyncJob
    새 작업 생성, 바로 전 작업이 끝내지 못한 큐 항목(PENDING/FAILED)을 이어받음
    """
    job = sync_repo.create_job(db, job_type)
    previous = sync_repo.get_latest_before(db, job)
    if previous is not None:
        copied = sync_repo.copy_unfinished(db, previous.sync_id, job.sync_id)
        if copied:
            logger.info("이전 작업의 미처리 항목 %d건을 이어받음", copied)
    db.commit()
    return job


@contextmanager
def sync_lock(db: Session) -> Iterator[bool]:
    """
    (db) -> Iterator[bool]
    동기화 실행 중 표시용 PostgreSQL advisory lock, 잡았으면 True
    별도 연결로 잡아 두므로 프로세스가 죽으면 연결이 끊기며 lock도 자동으로 풀림
    → RUNNING 작업이 남아 있어도 lock을 잡을 수 있으면 비정상 종료된 작업으로 판단
    """
    engine = db.get_bind().engine
    with engine.connect() as conn:
        locked = bool(conn.scalar(select(func.pg_try_advisory_lock(SYNC_LOCK_KEY))))
        try:
            yield locked
        finally:
            # 연결이 풀로 돌아가도 lock이 남지 않도록 직접 해제
            if locked:
                conn.scalar(select(func.pg_advisory_unlock(SYNC_LOCK_KEY)))


def next_job(db: Session, today: date, *, allow_weekly: bool = True) -> SyncJob | None:
    """
    (db, today, allow_weekly) -> SyncJob | None
    이번에 실행할 작업을 정해서 RUNNING 상태로 반환, 실행할 게 없으면 None
    sync_lock을 잡은 상태에서 호출 (다른 곳에서 실행 중이면 여기까지 오지 않음)
    1. RUNNING 작업이 남아 있으면 비정상 종료된 것이므로 이어서 실행
    2. 이월된 작업이 있으면 실행일이 됐을 때만 이어서 실행
    3. INITIAL이 필요하면 INITIAL
    4. 수요일이면 WEEKLY (allow_weekly일 때, 오늘 이미 실행했으면 건너뜀)
    """
    running = sync_repo.get_running(db)
    if running is not None:
        logger.warning(
            "이전 동기화가 끝나지 않고 종료됨, %s 단계부터 이어서 실행 (%s)",
            running.step,
            running.sync_id,
        )
        return running

    deferred = sync_repo.get_deferred(db)
    if deferred is not None:
        if deferred.next_run_date is None or deferred.next_run_date > today:
            return None
        sync_repo.update_job(
            db, deferred, status=SyncStatus.RUNNING, next_run_date=None
        )
        db.commit()
        return deferred

    if needs_initial(db):
        return start_job(db, SyncJobType.INITIAL)

    if allow_weekly and today.weekday() == WEEKLY_WEEKDAY:
        latest = sync_repo.get_latest(db)
        # 오늘(또는 그 이후) 시작한 WEEKLY가 있으면 같은 날 두 번 실행하지 않음
        ran_today = (
            latest is not None
            and latest.job_type == SyncJobType.WEEKLY
            and latest.started_at.astimezone(mapper.KST).date() >= today
        )
        if not ran_today:
            return start_job(db, SyncJobType.WEEKLY)
    return None


def run_sync(
    db: Session,
    client: TourApiClient,
    *,
    today: date | None = None,
    allow_weekly: bool = True,
    **service_options: Any,
) -> SyncJob | None:
    """
    (db, client, today, allow_weekly, **service_options) -> SyncJob | None
    실행할 작업을 정해서 실행, 실행한 작업(결과 상태 포함) 또는 None 반환
    service_options는 SyncService에 그대로 전달 (max_retries, sleep 등)
    """
    today = today or today_kst()
    with sync_lock(db) as locked:
        if not locked:
            logger.info(
                "%s: 다른 곳에서 동기화가 실행 중이라 건너뜀",
                ErrorCode.SYNC_ALREADY_RUNNING.code,
            )
            return None

        job = next_job(db, today, allow_weekly=allow_weekly)
        if job is None:
            return None
        service_options.setdefault("year_range", get_settings().sync_year_range)
        return SyncService(db, client, today=today, **service_options).run(job)


def run_sync_with_defaults(*, allow_weekly: bool = True) -> SyncJob | None:
    """
    (allow_weekly) -> SyncJob | None
    설정의 DB와 TourAPI 키로 세션/클라이언트를 열어 run_sync 실행
    서버 기동 시에는 allow_weekly=False (INITIAL, 이월 작업만)
    """
    with get_sessionmaker()() as db, create_tourapi_client() as client:
        return run_sync(db, client, allow_weekly=allow_weekly)
