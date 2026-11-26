# =====================================================================================
# festa_box/models/event.py
# Event, EventInfo(1:1), EventImage(1:N) 테이블
#
# repositories/event_repo.py에서 사용
# =====================================================================================

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from festa_box.db.base import Base
from festa_box.models.enums import ApprovalStatus, EventSource, db_enum
from festa_box.models.region import Region


class Event(Base):
    """
    축제/행사 기본 정보, TourAPI 동기화(TOURAPI)와 client 추가 요청(USER)으로 생성
    approval_status = APPROVED인 이벤트만 client에 노출
    """
    __tablename__ = "event"
    __table_args__ = (
        ForeignKeyConstraint(
            ["lDongRegnCd", "lDongSignguCd"],
            ["region.sd_code", "region.sgg_code"],
        ),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # TourAPI.contentid, USER 이벤트는 None (NULL은 UNIQUE 중복 검사 대상 아님)
    content_id: Mapped[str | None] = mapped_column(String, unique=True)
    source: Mapped[EventSource] = mapped_column(db_enum(EventSource))
    approval_status: Mapped[ApprovalStatus] = mapped_column(
        db_enum(ApprovalStatus)
    )
    reject_reason: Mapped[str | None] = mapped_column(String)     # REJECTED일 때 사유
    reviewed_at: Mapped[datetime | None] = mapped_column(         # 마지막 승인/거절 시각
        DateTime(timezone=True)
    )
    title: Mapped[str] = mapped_column(String)
    start_date: Mapped[date] = mapped_column(Date)                # eventstartdate
    end_date: Mapped[date] = mapped_column(Date)                  # eventenddate
    addr1: Mapped[str | None] = mapped_column(String)
    addr2: Mapped[str | None] = mapped_column(String)
    lDongRegnCd: Mapped[str] = mapped_column(String)              # region.sd_code
    lDongSignguCd: Mapped[str] = mapped_column(String)            # region.sgg_code
    modified_time: Mapped[datetime | None] = mapped_column(       # 변경 감지용
        DateTime(timezone=True)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # 응답에 지역 이름을 넣기 위한 조회 전용 관계 (지역 변경은 코드 컬럼으로만)
    region: Mapped[Region] = relationship(viewonly=True)

    # Event를 지우면 EventInfo, EventImage도 함께 삭제
    info: Mapped["EventInfo | None"] = relationship(
        back_populates="event", cascade="all, delete-orphan"
    )
    # 이미지는 sort_order 순서 (같으면 image_id로 순서 고정)
    images: Mapped[list["EventImage"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        order_by="(EventImage.sort_order, EventImage.image_id)",
    )


class EventInfo(Base):
    """
    이벤트 상세 정보 (TourAPI detailIntro2), Event와 1:1
    """
    __tablename__ = "event_info"

    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("event.event_id", ondelete="CASCADE"), primary_key=True
    )
    agelimit: Mapped[str | None] = mapped_column(String)
    bookingplace: Mapped[str | None] = mapped_column(String)
    discountinfofestival: Mapped[str | None] = mapped_column(String)
    eventhomepage: Mapped[str | None] = mapped_column(String)
    eventplace: Mapped[str | None] = mapped_column(String)
    placeinfo: Mapped[str | None] = mapped_column(String)
    playtime: Mapped[str | None] = mapped_column(String)
    program: Mapped[str | None] = mapped_column(String)
    sponsor1: Mapped[str | None] = mapped_column(String)
    sponsor1tel: Mapped[str | None] = mapped_column(String)
    sponsor2: Mapped[str | None] = mapped_column(String)
    sponsor2tel: Mapped[str | None] = mapped_column(String)
    usetimefestival: Mapped[str | None] = mapped_column(String)

    event: Mapped[Event] = relationship(back_populates="info")


class EventImage(Base):
    """
    이벤트 이미지 (TourAPI detailImage2), Event와 1:N
    is_poster = True인 이미지를 썸네일로 사용
    """
    __tablename__ = "event_image"
    __table_args__ = (UniqueConstraint("event_id", "image_url"),)

    image_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("event.event_id", ondelete="CASCADE")
    )
    image_url: Mapped[str] = mapped_column(String)                # originimgurl
    # imgname에 "포스터"가 포함되면 True
    is_poster: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    # 이미지 순서 (0부터), TourAPI 응답 순서 또는 추가 요청의 image_urls 순서
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    event: Mapped[Event] = relationship(back_populates="images")
