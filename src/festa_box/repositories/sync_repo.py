# =====================================================================================
# festa_box/repositories/sync_repo.py
# SyncJob, SyncQueue 테이블 쿼리
# (작업 생성/상태 변경, 큐 추가/PENDING 조회/상태 변경, RUNNING 작업 확인)
#
# services/sync_service.py에서 사용
# =====================================================================================

import uuid
from datetime import date
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from festa_box.models import SyncJob, SyncQueue
from festa_box.models.enums import SyncJobType, SyncQueueStatus, SyncStatus, SyncStep


def create_job(db: Session, job_type: SyncJobType) -> SyncJob:
    """
    (db, job_type) -> SyncJob
    REGION 단계부터 시작하는 RUNNING 작업 생성 후 flush
    """
    job = SyncJob(job_type=job_type, status=SyncStatus.RUNNING, step=SyncStep.REGION)
    db.add(job)
    db.flush()
    return job


def update_job(db: Session, job: SyncJob, **fields: Any) -> SyncJob:
    """
    (db, job, **fields) -> SyncJob
    작업 상태/단계/이월 정보 등 변경 후 flush
    """
    for name, value in fields.items():
        setattr(job, name, value)
    db.flush()
    return job


def get_running(db: Session) -> SyncJob | None:
    """
    (db) -> SyncJob | None
    실행 중(RUNNING)인 작업
    """
    return db.scalar(select(SyncJob).where(SyncJob.status == SyncStatus.RUNNING))


def get_deferred(db: Session) -> SyncJob | None:
    """
    (db) -> SyncJob | None
    이월(DEFERRED)되어 기다리는 작업 중 가장 먼저 시작한 것
    """
    return db.scalar(
        select(SyncJob)
        .where(SyncJob.status == SyncStatus.DEFERRED)
        .order_by(SyncJob.started_at)
        .limit(1)
    )


def get_deferred_due(db: Session, today: date) -> SyncJob | None:
    """
    (db, today) -> SyncJob | None
    오늘 이어서 실행할 차례인 이월 작업 (next_run_date <= today)
    """
    job = get_deferred(db)
    if job is not None and job.next_run_date is not None and job.next_run_date <= today:
        return job
    return None


def get_latest(db: Session) -> SyncJob | None:
    """
    (db) -> SyncJob | None
    가장 최근에 시작한 작업
    """
    return db.scalar(select(SyncJob).order_by(SyncJob.started_at.desc()).limit(1))


def get_latest_before(db: Session, job: SyncJob) -> SyncJob | None:
    """
    (db, job) -> SyncJob | None
    job 바로 전에 시작한 작업 (못 끝낸 큐 항목을 이어받을 때 사용)
    """
    return db.scalar(
        select(SyncJob)
        .where(SyncJob.sync_id != job.sync_id, SyncJob.started_at <= job.started_at)
        .order_by(SyncJob.started_at.desc())
        .limit(1)
    )


def enqueue(db: Session, sync_id: uuid.UUID, content_id: str, step: SyncStep) -> None:
    """
    (db, sync_id, content_id, step) -> None
    처리할 항목을 PENDING으로 추가, 같은 작업에 이미 있으면 PENDING으로 되돌림
    """
    stmt = insert(SyncQueue).values(
        queue_id=uuid.uuid4(),
        sync_id=sync_id,
        content_id=content_id,
        step=step,
        status=SyncQueueStatus.PENDING,
        retry_count=0,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[SyncQueue.sync_id, SyncQueue.content_id, SyncQueue.step],
        set_={"status": SyncQueueStatus.PENDING, "retry_count": 0},
    )
    db.execute(stmt)


def copy_unfinished(db: Session, from_id: uuid.UUID, to_id: uuid.UUID) -> int:
    """
    (db, from_id, to_id) -> int
    이전 작업에서 끝내지 못한 항목(PENDING, FAILED)을 새 작업의 PENDING으로 복사
    복사한 항목 수 반환
    """
    unfinished = select(SyncQueue.content_id, SyncQueue.step).where(
        SyncQueue.sync_id == from_id,
        SyncQueue.status != SyncQueueStatus.DONE,
    )
    rows = [
        {
            "queue_id": uuid.uuid4(),
            "sync_id": to_id,
            "content_id": content_id,
            "step": step,
            "status": SyncQueueStatus.PENDING,
            "retry_count": 0,
        }
        for content_id, step in db.execute(unfinished)
    ]
    if rows:
        db.execute(insert(SyncQueue).values(rows).on_conflict_do_nothing())
    return len(rows)


def list_pending(
    db: Session, sync_id: uuid.UUID, step: SyncStep, limit: int = 100
) -> list[SyncQueue]:
    """
    (db, sync_id, step, limit) -> list[SyncQueue]
    해당 작업, 해당 단계의 PENDING 항목을 limit개까지 조회
    """
    return list(
        db.scalars(
            select(SyncQueue)
            .where(
                SyncQueue.sync_id == sync_id,
                SyncQueue.step == step,
                SyncQueue.status == SyncQueueStatus.PENDING,
            )
            .order_by(SyncQueue.content_id)
            .limit(limit)
        )
    )


def update_item(
    db: Session, item: SyncQueue, status: SyncQueueStatus, retry_count: int = 0
) -> SyncQueue:
    """
    (db, item, status, retry_count) -> SyncQueue
    큐 항목 상태와 재시도 횟수 변경 후 flush
    """
    item.status = status
    item.retry_count = retry_count
    db.flush()
    return item


def has_failed(db: Session, sync_id: uuid.UUID) -> bool:
    """
    (db, sync_id) -> bool
    작업에 실패(FAILED)한 항목이 있는지
    """
    query = select(
        exists().where(
            SyncQueue.sync_id == sync_id, SyncQueue.status == SyncQueueStatus.FAILED
        )
    )
    return bool(db.scalar(query))
