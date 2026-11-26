# =====================================================================================
# festa_box/schemas/event.py
# client와 주고받는 이벤트 요청/응답 스키마, 진행 상태(EventStatus) 계산
#
# api/routes/events.py, services/event_service.py에서 사용
# =====================================================================================

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Self
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator

from festa_box.models import Event
from festa_box.models.enums import ApprovalStatus
from festa_box.schemas.common import PageReq, invalid_param
from festa_box.schemas.region import RegionRes

# 진행 상태 계산 기준 시간대
KST = ZoneInfo("Asia/Seoul")


class EventStatus(StrEnum):
    """
    오늘 날짜 기준 이벤트 진행 상태, DB에 저장하지 않고 응답 생성 시 계산
    """
    UPCOMING = "UPCOMING"   # today < start_date
    ONGOING = "ONGOING"     # start_date <= today <= end_date
    ENDED = "ENDED"         # today > end_date


class EventSort(StrEnum):
    """
    이벤트 목록 정렬 방식, 보내지 않으면 기본순 (시작일 → 제목)
    """
    DATE_ASC = "date_asc"       # 시작일 오름차순
    DATE_DESC = "date_desc"     # 시작일 내림차순
    TITLE_ASC = "title_asc"     # 제목 오름차순 (가나다)
    TITLE_DESC = "title_desc"   # 제목 내림차순


def today_kst() -> date:
    """
    () -> date
    Asia/Seoul 기준 오늘 날짜
    """
    return datetime.now(KST).date()


def get_event_status(start_date: date, end_date: date, today: date) -> EventStatus:
    """
    (start_date, end_date, today) -> EventStatus
    today가 기간 앞이면 UPCOMING, 기간 안이면 ONGOING, 지났으면 ENDED
    """
    if today < start_date:
        return EventStatus.UPCOMING
    if today > end_date:
        return EventStatus.ENDED
    return EventStatus.ONGOING


# ---- Response ----

class EventRes(BaseModel):
    """
    이벤트 목록 조회의 항목 (필수 요소만)
    status, thumbnail_url은 모델에 없는 값이라 from_model()로 생성
    """
    event_id: uuid.UUID
    title: str
    start_date: date
    end_date: date
    status: EventStatus
    addr1: str | None
    addr2: str | None
    thumbnail_url: str | None       # 포스터 → 첫 번째 이미지 → None
    region: RegionRes

    @classmethod
    def from_model(cls, event: Event, today: date | None = None) -> Self:
        """
        (event, today) -> EventRes
        Event 모델로 응답 생성, today를 주지 않으면 KST 오늘 날짜로 상태 계산
        event.region, event.images를 읽으므로 세션이 열려 있을 때 호출
        """
        today = today or today_kst()
        # 포스터 → 첫 번째 이미지 → None 순서로 썸네일 선택
        poster = next((img for img in event.images if img.is_poster), None)
        thumbnail = poster or (event.images[0] if event.images else None)

        return cls(
            event_id=event.event_id,
            title=event.title,
            start_date=event.start_date,
            end_date=event.end_date,
            status=get_event_status(event.start_date, event.end_date, today),
            addr1=event.addr1,
            addr2=event.addr2,
            thumbnail_url=thumbnail.image_url if thumbnail else None,
            region=RegionRes.model_validate(event.region),
        )


class EventInfoBase(BaseModel):
    """
    EventInfo 필드 모음 (TourAPI detailIntro2 항목)
    EventInfoRes, EventInfoReq가 상속
    """
    agelimit: str | None = None
    bookingplace: str | None = None
    discountinfofestival: str | None = None
    eventhomepage: str | None = None
    eventplace: str | None = None
    placeinfo: str | None = None
    playtime: str | None = None
    program: str | None = None
    sponsor1: str | None = None
    sponsor1tel: str | None = None
    sponsor2: str | None = None
    sponsor2tel: str | None = None
    usetimefestival: str | None = None


class EventInfoRes(EventInfoBase):
    """
    이벤트 상세 정보 응답, EventInfo 모델에서 바로 변환 (model_validate)
    """
    model_config = ConfigDict(from_attributes=True)


class EventImageRes(BaseModel):
    """
    이벤트 이미지 응답, EventImage 모델에서 바로 변환 (model_validate)
    """
    model_config = ConfigDict(from_attributes=True)

    image_id: uuid.UUID
    image_url: str
    is_poster: bool


class EventListRes(BaseModel):
    """
    이벤트 목록 조회 응답
    """
    items: list[EventRes]
    page: int
    size: int
    total_count: int


class EventDetailRes(BaseModel):
    """
    이벤트 상세 정보 조회 응답 (이벤트 하나)
    """
    event: EventRes
    info: EventInfoRes | None       # detailIntro2 이월로 아직 비어 있을 수 있음
    images: list[EventImageRes]     # 포스터 먼저, 없으면 빈 리스트

    @classmethod
    def from_model(cls, event: Event, today: date | None = None) -> Self:
        """
        (event, today) -> EventDetailRes
        Event 모델과 연결된 info, images로 응답 생성
        images는 포스터를 앞으로 (나머지는 기존 순서 유지)
        """
        images = sorted(event.images, key=lambda img: not img.is_poster)
        return cls(
            event=EventRes.from_model(event, today),
            info=EventInfoRes.model_validate(event.info) if event.info else None,
            images=[EventImageRes.model_validate(img) for img in images],
        )


class EventCreateRes(BaseModel):
    """
    이벤트 추가 요청 응답
    """
    event_id: uuid.UUID
    approval_status: ApprovalStatus     # 항상 PENDING


# ---- Request ----

class EventFilterReq(PageReq):
    """
    이벤트 목록 조회의 공통 필터 (진행 상태, 기간, 지난 행사 숨기기, 정렬)
    from_date ~ to_date와 기간이 겹치는 이벤트 조회
    EventListReq, RegionEventListReq가 상속
    """
    status: EventStatus | None = None
    from_date: date | None = None           # end_date >= from_date
    to_date: date | None = None             # start_date <= to_date
    hide_ended: bool = False                # true면 end_date >= today만
    sort: EventSort | None = None           # 없으면 시작일 → 제목 순

    @model_validator(mode="after")
    def check_period(self) -> Self:
        """
        from_date > to_date면 REQ_INVALID_PARAM
        """
        if self.from_date and self.to_date and self.from_date > self.to_date:
            raise invalid_param("from_date는 to_date보다 늦을 수 없습니다")
        return self


class EventListReq(EventFilterReq):
    """
    이벤트 목록 조회 쿼리 파라미터, sgg_code는 sd_code와 함께 보내야 함
    """
    sd_code: str | None = None
    sgg_code: str | None = None             # sd_code와 함께 사용

    @model_validator(mode="after")
    def check_region(self) -> Self:
        """
        sd_code 없이 sgg_code만 오면 REQ_INVALID_PARAM
        """
        if self.sgg_code is not None and self.sd_code is None:
            raise invalid_param("sgg_code는 sd_code와 함께 보내야 합니다")
        return self


class RegionEventListReq(EventFilterReq):
    """
    지역별 이벤트 목록 조회 쿼리 파라미터 (시도 코드는 경로로 받음)
    sgg_code가 없으면 시도 전체, 있으면 해당 시군구만 조회
    """
    sgg_code: str | None = None


class EventInfoReq(EventInfoBase):
    """
    이벤트 상세 정보 입력 (추가 요청, 어드민 수정에서 사용)
    """
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EventCreateReq(BaseModel):
    """
    client의 이벤트 추가 요청, 저장 시 source = USER, approval_status = PENDING
    """
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1)
    start_date: date
    end_date: date                          # start_date 이상
    lDongRegnCd: str = Field(min_length=1)
    lDongSignguCd: str = Field(min_length=1)
    addr1: str | None = None
    addr2: str | None = None
    info: EventInfoReq | None = None
    image_urls: list[str] = []
    poster_url: str | None = None           # image_urls 중 포스터로 쓸 이미지

    @model_validator(mode="after")
    def check_values(self) -> Self:
        """
        기간 역전, 이미지 URL 중복, image_urls에 없는 poster_url이면 REQ_INVALID_PARAM
        """
        if self.end_date < self.start_date:
            raise invalid_param("end_date는 start_date보다 빠를 수 없습니다")
        # (event_id, image_url) UNIQUE 제약에 걸리지 않도록 미리 확인
        if len(set(self.image_urls)) != len(self.image_urls):
            raise invalid_param("image_urls에 중복된 URL이 있습니다")
        if self.poster_url is not None and self.poster_url not in self.image_urls:
            raise invalid_param("poster_url은 image_urls 중 하나여야 합니다")
        return self
