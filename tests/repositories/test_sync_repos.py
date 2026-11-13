# =====================================================================================
# tests/repositories/test_sync_repos.py
# repositories/region_repo.py, event_repo.py, sync_repo.py 테스트 (동기화용 쿼리)
#
# db_session fixture는 tests/conftest.py에 정의 (테스트 DB 사용)
# =====================================================================================

from datetime import date

import pytest

from festa_box.models import Event, EventImage, Region
from festa_box.models.enums import (
    ApprovalStatus,
    EventSource,
    SyncJobType,
    SyncQueueStatus,
    SyncStatus,
    SyncStep,
)
from festa_box.repositories import event_repo, region_repo, sync_repo


def make_region(sd: str = "11", sgg: str = "110", name: str = "종로구") -> Region:
    return Region(sd_code=sd, sd_name="서울특별시", sgg_code=sgg, sgg_name=name)


@pytest.fixture
def event(db_session) -> Event:
    """
    (db_session) -> Event
    지역과 함께 저장된 TOURAPI 이벤트 하나
    """
    region_repo.upsert_many(db_session, [make_region()])
    return event_repo.add(
        db_session,
        Event(
            content_id="1000",
            source=EventSource.TOURAPI,
            approval_status=ApprovalStatus.APPROVED,
            title="축제",
            start_date=date(2026, 5, 1),
            end_date=date(2026, 5, 3),
            lDongRegnCd="11",
            lDongSignguCd="110",
        ),
    )


# ---- region_repo ----

def test_region_upsert_inserts_and_updates_names(db_session):
    region_repo.upsert_many(db_session, [make_region(), make_region(sgg="140")])
    region_repo.upsert_many(db_session, [make_region(name="종로구(변경)")])

    regions = region_repo.list_all(db_session)

    assert [(r.sgg_code, r.sgg_name) for r in regions] == [
        ("110", "종로구(변경)"),
        ("140", "종로구"),
    ]
    assert region_repo.list_codes(db_session) == {("11", "110"), ("11", "140")}


def test_region_exists_code(db_session):
    region_repo.upsert_many(db_session, [make_region()])

    assert region_repo.exists_code(db_session, "11", "110")
    assert not region_repo.exists_code(db_session, "11", "999")


def test_region_upsert_empty(db_session):
    region_repo.upsert_many(db_session, [])
    assert region_repo.list_all(db_session) == []


# ---- event_repo ----

def test_event_has_any(db_session, event):
    assert event_repo.has_any(db_session)


def test_event_has_any_empty(db_session):
    assert not event_repo.has_any(db_session)


def test_event_get_by_content_ids(db_session, event):
    found = event_repo.get_by_content_ids(db_session, ["1000", "9999"])

    assert found == {"1000": event}
    assert event_repo.get_by_content_id(db_session, "1000") is event
    assert event_repo.get_by_content_ids(db_session, []) == {}


def test_event_update_fields(db_session, event):
    event_repo.update_fields(db_session, event, {"title": "새 제목", "addr1": "주소"})

    db_session.expire_all()
    saved = event_repo.get_by_content_id(db_session, "1000")
    assert (saved.title, saved.addr1) == ("새 제목", "주소")


def test_event_upsert_info(db_session, event):
    event_repo.upsert_info(db_session, event.event_id, {"eventplace": "광장"})
    event_repo.upsert_info(db_session, event.event_id, {"eventplace": "공원"})

    db_session.expire_all()
    assert event_repo.get_by_content_id(db_session, "1000").info.eventplace == "공원"


def test_event_replace_images(db_session, event):
    first = [EventImage(image_url="a"), EventImage(image_url="b")]
    event_repo.replace_images(db_session, event.event_id, first)
    event_repo.replace_images(
        db_session, event.event_id, [EventImage(image_url="c", is_poster=True)]
    )

    images = event_repo.get_by_content_id(db_session, "1000").images
    assert [(img.image_url, img.is_poster) for img in images] == [("c", True)]


# ---- sync_repo ----

def test_create_and_get_running_job(db_session):
    job = sync_repo.create_job(db_session, SyncJobType.INITIAL)

    assert (job.status, job.step) == (SyncStatus.RUNNING, SyncStep.REGION)
    assert sync_repo.get_running(db_session) is job
    assert sync_repo.get_latest(db_session) is job


def test_deferred_due(db_session):
    job = sync_repo.create_job(db_session, SyncJobType.INITIAL)
    sync_repo.update_job(
        db_session, job, status=SyncStatus.DEFERRED, next_run_date=date(2026, 5, 2)
    )

    assert sync_repo.get_running(db_session) is None
    assert sync_repo.get_deferred(db_session) is job
    assert sync_repo.get_deferred_due(db_session, date(2026, 5, 1)) is None
    assert sync_repo.get_deferred_due(db_session, date(2026, 5, 2)) is job
    assert sync_repo.get_deferred_due(db_session, date(2026, 5, 3)) is job


def test_latest_and_previous_job(db_session):
    first = sync_repo.create_job(db_session, SyncJobType.INITIAL)
    second = sync_repo.create_job(db_session, SyncJobType.WEEKLY)

    assert sync_repo.get_latest(db_session) is second
    assert sync_repo.get_latest_before(db_session, second) is first
    assert sync_repo.get_latest_before(db_session, first) is None


def test_enqueue_and_list_pending(db_session):
    job = sync_repo.create_job(db_session, SyncJobType.INITIAL)
    for content_id in ("2", "1"):
        sync_repo.enqueue(db_session, job.sync_id, content_id, SyncStep.INTRO)
    sync_repo.enqueue(db_session, job.sync_id, "1", SyncStep.IMAGE)

    intro = sync_repo.list_pending(db_session, job.sync_id, SyncStep.INTRO)

    assert [item.content_id for item in intro] == ["1", "2"]
    assert sync_repo.list_pending(db_session, job.sync_id, SyncStep.INTRO, limit=1)[
        0
    ].content_id == "1"


def test_enqueue_again_resets_to_pending(db_session):
    job = sync_repo.create_job(db_session, SyncJobType.INITIAL)
    sync_repo.enqueue(db_session, job.sync_id, "1", SyncStep.INTRO)
    [item] = sync_repo.list_pending(db_session, job.sync_id, SyncStep.INTRO)
    sync_repo.update_item(db_session, item, SyncQueueStatus.DONE)

    sync_repo.enqueue(db_session, job.sync_id, "1", SyncStep.INTRO)
    db_session.expire_all()

    assert len(sync_repo.list_pending(db_session, job.sync_id, SyncStep.INTRO)) == 1


def test_update_item_and_has_failed(db_session):
    job = sync_repo.create_job(db_session, SyncJobType.INITIAL)
    sync_repo.enqueue(db_session, job.sync_id, "1", SyncStep.INTRO)
    [item] = sync_repo.list_pending(db_session, job.sync_id, SyncStep.INTRO)

    assert not sync_repo.has_failed(db_session, job.sync_id)
    sync_repo.update_item(db_session, item, SyncQueueStatus.FAILED, retry_count=3)

    assert sync_repo.has_failed(db_session, job.sync_id)
    assert item.retry_count == 3
    assert sync_repo.list_pending(db_session, job.sync_id, SyncStep.INTRO) == []


def test_copy_unfinished(db_session):
    old = sync_repo.create_job(db_session, SyncJobType.INITIAL)
    for content_id in ("done", "pending", "failed"):
        sync_repo.enqueue(db_session, old.sync_id, content_id, SyncStep.IMAGE)
    items = {
        i.content_id: i
        for i in sync_repo.list_pending(db_session, old.sync_id, SyncStep.IMAGE)
    }
    sync_repo.update_item(db_session, items["done"], SyncQueueStatus.DONE)
    sync_repo.update_item(db_session, items["failed"], SyncQueueStatus.FAILED, 3)
    new = sync_repo.create_job(db_session, SyncJobType.WEEKLY)

    copied = sync_repo.copy_unfinished(db_session, old.sync_id, new.sync_id)

    pending = sync_repo.list_pending(db_session, new.sync_id, SyncStep.IMAGE)
    assert copied == 2
    assert [(i.content_id, i.retry_count) for i in pending] == [
        ("failed", 0),
        ("pending", 0),
    ]
