# =====================================================================================
# tests/models/test_tables.py
# models/ 테이블 생성과 PK/FK/UNIQUE/CHECK 제약, 기본값 테스트
#
# db_engine, db_session fixture는 tests/conftest.py에 정의 (테스트 DB 사용)
# =====================================================================================

import uuid
from datetime import date

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from festa_box.models import Event, EventImage, EventInfo, Region, SyncJob, SyncQueue
from festa_box.models.enums import (
    ApprovalStatus,
    EventSource,
    SyncJobType,
    SyncQueueStatus,
    SyncStatus,
    SyncStep,
)

# 생성되어야 하는 테이블 이름
TABLES = {"region", "event", "event_info", "event_image", "sync_job", "sync_queue"}


@pytest.fixture
def region(db_session) -> Region:
    """
    (db_session) -> Region
    이벤트가 참조할 지역 한 건을 미리 저장
    """
    region = Region(sd_code="11", sd_name="서울특별시", sgg_code="110", sgg_name="종로구")
    db_session.add(region)
    db_session.flush()
    return region


def make_event(region: Region, **overrides) -> Event:
    """
    (region, **overrides) -> Event
    필수값을 채운 TOURAPI 이벤트 생성, overrides로 필드 값 변경
    """
    fields = {
        "content_id": "1000",
        "source": EventSource.TOURAPI,
        "approval_status": ApprovalStatus.APPROVED,
        "title": "테스트 축제",
        "start_date": date(2026, 5, 1),
        "end_date": date(2026, 5, 3),
        "lDongRegnCd": region.sd_code,
        "lDongSignguCd": region.sgg_code,
    }
    fields.update(overrides)
    return Event(**fields)


def make_job() -> SyncJob:
    """
    () -> SyncJob
    실행 중인 INITIAL 동기화 작업 생성
    """
    return SyncJob(
        job_type=SyncJobType.INITIAL,
        status=SyncStatus.RUNNING,
        step=SyncStep.REGION,
    )


# ---- 테이블 구조 (inspector로 DB에 실제 생성된 제약 확인) ----

def test_tables_created(db_engine):
    assert TABLES <= set(inspect(db_engine).get_table_names())


@pytest.mark.parametrize(
    ("table", "columns"),
    [
        ("region", ["sd_code", "sgg_code"]),
        ("event", ["event_id"]),
        ("event_info", ["event_id"]),
        ("event_image", ["image_id"]),
        ("sync_job", ["sync_id"]),
        ("sync_queue", ["queue_id"]),
    ],
)
def test_primary_keys(db_engine, table, columns):
    pk = inspect(db_engine).get_pk_constraint(table)
    assert pk["constrained_columns"] == columns


@pytest.mark.parametrize(
    ("table", "columns", "ref_table", "ref_columns"),
    [
        ("event", ["lDongRegnCd", "lDongSignguCd"], "region", ["sd_code", "sgg_code"]),
        ("event_info", ["event_id"], "event", ["event_id"]),
        ("event_image", ["event_id"], "event", ["event_id"]),
        ("sync_queue", ["sync_id"], "sync_job", ["sync_id"]),
    ],
)
def test_foreign_keys(db_engine, table, columns, ref_table, ref_columns):
    fks = [
        (fk["constrained_columns"], fk["referred_table"], fk["referred_columns"])
        for fk in inspect(db_engine).get_foreign_keys(table)
    ]
    assert (columns, ref_table, ref_columns) in fks


@pytest.mark.parametrize(
    ("table", "columns"),
    [
        ("event", ["content_id"]),
        ("event_image", ["event_id", "image_url"]),
        ("sync_queue", ["sync_id", "content_id", "step"]),
    ],
)
def test_unique_constraints(db_engine, table, columns):
    uniques = inspect(db_engine).get_unique_constraints(table)
    assert columns in [uc["column_names"] for uc in uniques]


# ---- 제약 동작 (실제 INSERT로 확인) ----

def test_insert_event_with_info_and_images(db_session, region):
    event = make_event(region)
    event.info = EventInfo(eventplace="광화문 광장")
    event.images = [
        EventImage(image_url="https://img/1.jpg", is_poster=True),
        EventImage(image_url="https://img/2.jpg"),
    ]
    db_session.add(event)
    db_session.commit()

    saved = db_session.scalars(select(Event).where(Event.content_id == "1000")).one()
    assert isinstance(saved.event_id, uuid.UUID)
    assert saved.created_at is not None
    assert saved.updated_at is not None
    assert saved.info.eventplace == "광화문 광장"
    assert sorted(img.is_poster for img in saved.images) == [False, True]


def test_user_events_allow_null_content_id(db_session, region):
    # USER 이벤트는 content_id가 없으므로 NULL이 여러 개여도 UNIQUE 위반 아님
    db_session.add_all([
        make_event(region, content_id=None, source=EventSource.USER),
        make_event(region, content_id=None, source=EventSource.USER),
    ])
    db_session.flush()


def test_duplicate_content_id_rejected(db_session, region):
    db_session.add_all([make_event(region), make_event(region)])
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_event_requires_existing_region(db_session):
    unknown = Region(sd_code="99", sd_name="", sgg_code="999", sgg_name="")
    db_session.add(make_event(unknown))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_duplicate_image_url_rejected(db_session, region):
    event = make_event(region)
    event.images = [
        EventImage(image_url="https://img/1.jpg"),
        EventImage(image_url="https://img/1.jpg"),
    ]
    db_session.add(event)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_invalid_enum_value_rejected(db_session, region):
    # ORM을 거치지 않고 Enum에 없는 값을 넣어도 CHECK 제약으로 막혀야 함
    with pytest.raises(IntegrityError):
        db_session.execute(
            text(
                "INSERT INTO event (event_id, source, approval_status, title, "
                'start_date, end_date, "lDongRegnCd", "lDongSignguCd") '
                "VALUES (:id, 'FOO', 'APPROVED', 't', '2026-01-01', '2026-01-01', "
                ":sd, :sgg)"
            ),
            {"id": uuid.uuid4(), "sd": region.sd_code, "sgg": region.sgg_code},
        )


def test_delete_event_cascades(db_session, region):
    event = make_event(region)
    event.info = EventInfo()
    event.images = [EventImage(image_url="https://img/1.jpg")]
    db_session.add(event)
    db_session.flush()

    db_session.delete(event)
    db_session.flush()

    assert db_session.scalars(select(EventInfo)).all() == []
    assert db_session.scalars(select(EventImage)).all() == []


def test_sync_queue_defaults_and_unique(db_session):
    job = make_job()
    job.queue = [
        SyncQueue(content_id="1000", step=step, status=SyncQueueStatus.PENDING)
        for step in (SyncStep.INTRO, SyncStep.IMAGE)
    ]
    db_session.add(job)
    db_session.flush()

    assert job.started_at is not None
    assert [q.retry_count for q in job.queue] == [0, 0]

    # 같은 작업, 같은 content_id, 같은 단계는 중복 불가
    db_session.add(
        SyncQueue(
            sync_id=job.sync_id,
            content_id="1000",
            step=SyncStep.INTRO,
            status=SyncQueueStatus.PENDING,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
