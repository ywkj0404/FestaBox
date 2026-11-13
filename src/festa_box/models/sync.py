# =====================================================================================
# festa_box/models/sync.py
# SyncJob(동기화 작업 상태), SyncQueue(이월 대상 목록) 테이블
#
# repositories/sync_repo.py에서 사용
# =====================================================================================

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from festa_box.db.base import Base
from festa_box.models.enums import (
    SyncJobType,
    SyncQueueStatus,
    SyncStatus,
    SyncStep,
    db_enum,
)


class SyncJob(Base):
    """
    동기화 작업 한 번의 실행 상태
    한도 초과로 이월되면 status = DEFERRED, 다음날 next_run_date에 이어서 실행
    """
    __tablename__ = "sync_job"

    sync_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_type: Mapped[SyncJobType] = mapped_column(db_enum(SyncJobType))
    status: Mapped[SyncStatus] = mapped_column(db_enum(SyncStatus))
    step: Mapped[SyncStep] = mapped_column(db_enum(SyncStep))
    next_run_date: Mapped[date | None] = mapped_column(Date)  # DEFERRED일 때 실행일
    next_year: Mapped[int | None] = mapped_column(Integer)    # FESTIVAL 이월 시 연도
    # now()는 트랜잭션 시작 시각이라 한 트랜잭션에서 만든 작업끼리 순서가 같아짐
    # 실제 INSERT 시각(clock_timestamp)으로 넣어 작업 순서를 구분
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=func.clock_timestamp(),
        server_default=func.now(),
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String)  # Error 섹션 내부 코드

    queue: Mapped[list["SyncQueue"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


class SyncQueue(Base):
    """
    INTRO/IMAGE 단계에서 처리할 content_id 목록
    이월 시 PENDING으로 남겨 두고 다음 실행에서 PENDING부터 이어서 처리
    """
    __tablename__ = "sync_queue"
    __table_args__ = (UniqueConstraint("sync_id", "content_id", "step"),)

    queue_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    sync_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sync_job.sync_id", ondelete="CASCADE")
    )
    content_id: Mapped[str] = mapped_column(String)
    step: Mapped[SyncStep] = mapped_column(db_enum(SyncStep))
    status: Mapped[SyncQueueStatus] = mapped_column(
        db_enum(SyncQueueStatus)
    )
    retry_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )

    job: Mapped[SyncJob] = relationship(back_populates="queue")
