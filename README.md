# 객체 정의

## DB 객체

### Enum

#### EventSource
```
TOURAPI    # TourAPI 동기화로 들어온 이벤트
USER       # client 추가 요청으로 들어온 이벤트
```

#### ApprovalStatus
```
PENDING    # 어드민 컨펌 대기 (USER 이벤트 기본값)
APPROVED   # client 조회 가능 (TOURAPI 이벤트 기본값)
REJECTED   # 거절됨
```

### 테이블

#### Event
```
event_id: uuid, pk
content_id: str | none, UNIQUE          # TourAPI.contentid, USER 이벤트는 none
source: EventSource
approval_status: ApprovalStatus
reject_reason: str | none               # REJECTED일 때 사유
reviewed_at: datetime | none            # 마지막 승인/거절 시각
title: str
start_date: date                        # TourAPI.eventstartdate (YYYYMMDD → date)
end_date: date                          # TourAPI.eventenddate (YYYYMMDD → date)
addr1: str | none
addr2: str | none
lDongRegnCd: str
lDongSignguCd: str
modified_time: datetime | none          # TourAPI.modifiedtime (YYYYMMDDHHMMSS), 변경 감지용
created_at: datetime
updated_at: datetime
FK => (lDongRegnCd, lDongSignguCd) → region(sd_code, sgg_code)
```

#### EventInfo
```
event_id: uuid, pk, fk(event.event_id)  # Event와 1:1
agelimit: str | none
bookingplace: str | none
discountinfofestival: str | none
eventhomepage: str | none
eventplace: str | none
placeinfo: str | none
playtime: str | none
program: str | none
sponsor1: str | none
sponsor1tel: str | none
sponsor2: str | none
sponsor2tel: str | none
usetimefestival: str | none
```

#### EventImage
```
image_id: uuid, pk
event_id: uuid, fk(event.event_id)
image_url: str                          # TourAPI.originimgurl
is_poster: bool = false                 # TourAPI.imgname에 "포스터"가 포함되면 true, true인 이미지를 썸네일로 사용
sort_order: int = 0                     # 이미지 순서 (0부터), TourAPI 응답 순서 또는 추가 요청의 image_urls 순서
UNIQUE => event_id + image_url
```

#### Region
```
sd_code: str, pk                        # TourAPI.lDongRegnCd
sd_name: str                            # TourAPI.lDongRegnNm
sgg_code: str, pk                       # TourAPI.lDongSignguCd
sgg_name: str                           # TourAPI.lDongSignguNm
PK => (sd_code, sgg_code)
```

#### SyncJob (동기화 작업 상태)
```
sync_id: uuid, pk
job_type: SyncJobType                   # INITIAL | WEEKLY
status: SyncStatus                      # RUNNING | DEFERRED | COMPLETED | FAILED | ABORTED
step: SyncStep                          # REGION | FESTIVAL | INTRO | IMAGE
next_run_date: date | none              # DEFERRED일 때 이어서 실행할 날짜
next_year: int | none                   # FESTIVAL 단계에서 이월됐을 때 이어서 조회할 연도
started_at: datetime
finished_at: datetime | none
last_error_code: str | none             # Error 섹션의 내부 코드
```

#### SyncQueue (이월 대상 목록)
```
queue_id: uuid, pk
sync_id: uuid, fk(sync_job.sync_id)
content_id: str
step: SyncStep                          # INTRO | IMAGE
status: SyncQueueStatus                 # PENDING | DONE | FAILED
retry_count: int = 0
UNIQUE => sync_id + content_id + step
```

## Client Response 스키마
server → client로 보내는 객체. event, event_info, event_image, region
event에 진행 상태 붙여서 보내기 ONGOING, UPCOMING, ENDED
client에는 `approval_status = APPROVED`인 이벤트만 내려줌

#### EventStatus (enum)
```
UPCOMING    # today < start_date
ONGOING     # start_date <= today <= end_date
ENDED       # today > end_date
```
- today는 Asia/Seoul 기준 날짜
- DB에 저장하지 않고 응답 생성 시 계산

#### RegionRes
```
sd_code: str
sd_name: str
sgg_code: str
sgg_name: str
```

#### EventRes (이벤트 목록 조회의 항목, 필수 요소만)
```
event_id: uuid
title: str
start_date: date
end_date: date
status: EventStatus
addr1: str | none
addr2: str | none
thumbnail_url: str | none               # 포스터(is_poster) → 첫 번째 이미지 → none
region: RegionRes
```

#### EventInfoRes
```
agelimit: str | none
bookingplace: str | none
discountinfofestival: str | none
eventhomepage: str | none
eventplace: str | none
placeinfo: str | none
playtime: str | none
program: str | none
sponsor1: str | none
sponsor1tel: str | none
sponsor2: str | none
sponsor2tel: str | none
usetimefestival: str | none
```

#### EventImageRes
```
image_id: uuid
image_url: str
is_poster: bool
```

#### RegionListRes (지역 목록 조회 응답)
```
items: list[RegionRes]
```

#### EventListRes (이벤트 목록 조회 응답)
```
items: list[EventRes]
page: int
size: int
total_count: int
```

#### EventDetailRes (이벤트 상세 정보 조회 응답, 이벤트 하나)
```
event: EventRes
info: EventInfoRes | none               # detailIntro2 이월로 아직 비어 있을 수 있음
images: list[EventImageRes]             # 포스터(is_poster) 먼저, 없으면 빈 리스트
```

#### EventCreateRes (이벤트 추가 요청 응답)
```
event_id: uuid
approval_status: ApprovalStatus         # 항상 PENDING
```

## Admin Response 스키마
server → admin으로 보내는 객체

#### AdminEventRes (승인 대기 목록 항목)
```
event: EventRes
source: EventSource
approval_status: ApprovalStatus
created_at: datetime
```

#### AdminEventListRes (승인 대기 목록 조회 응답)
```
items: list[AdminEventRes]
page: int
size: int
total_count: int
```

#### AdminEventDetailRes (이벤트 수정 응답)
```
event: EventRes
info: EventInfoRes | none
images: list[EventImageRes]
source: EventSource
approval_status: ApprovalStatus
reject_reason: str | none
reviewed_at: datetime | none
updated_at: datetime
```

#### EventApprovalRes (승인/거절 응답)
```
event_id: uuid
approval_status: ApprovalStatus
reject_reason: str | none
reviewed_at: datetime
```

## Client Request 스키마
client → server로 보내는 객체

#### EventListReq (이벤트 목록 조회 쿼리 파라미터)
```
page: int = 1
size: int = 20                          # 최대 100
sd_code: str | none = none
sgg_code: str | none = none             # sd_code와 함께 사용
status: EventStatus | none = none
from_date: date | none = none           # end_date >= from_date
to_date: date | none = none             # start_date <= to_date
hide_ended: bool = false                # true면 end_date >= today (지난 행사 숨기기)
sort: EventSort | none = none           # 없으면 시작일 → 제목 순
```

#### EventSort (enum, 이벤트 목록 정렬)
```
date_asc     # 시작일 오름차순
date_desc    # 시작일 내림차순
title_asc    # 제목 오름차순 (가나다)
title_desc   # 제목 내림차순
```
- hide_ended와 from_date를 함께 보내면 from_date와 today 중 늦은 날짜로 거름

#### EventInfoReq
```
agelimit: str | none
bookingplace: str | none
discountinfofestival: str | none
eventhomepage: str | none
eventplace: str | none
placeinfo: str | none
playtime: str | none
program: str | none
sponsor1: str | none
sponsor1tel: str | none
sponsor2: str | none
sponsor2tel: str | none
usetimefestival: str | none
```

#### EventCreateReq (이벤트 추가 요청)
```
title: str
start_date: date
end_date: date                          # start_date 이상
lDongRegnCd: str
lDongSignguCd: str
addr1: str | none
addr2: str | none
info: EventInfoReq | none
image_urls: list[str] = []
poster_url: str | none                  # image_urls 중 포스터로 쓸 이미지
```

## Admin Request 스키마
admin → server로 보내는 객체

#### AdminEventListReq (승인 대기 목록 조회 쿼리 파라미터)
```
page: int = 1
size: int = 20                          # 최대 100
approval_status: ApprovalStatus = PENDING
source: EventSource | none = none
```

#### EventUpdateReq (이벤트 수정, 보낸 필드만 수정)
```
title: str | none
start_date: date | none
end_date: date | none                   # 수정 후 start_date 이상이어야 함
lDongRegnCd: str | none
lDongSignguCd: str | none               # lDongRegnCd와 함께 수정
addr1: str | none
addr2: str | none
info: EventInfoReq | none
```
- approval_status는 이 요청으로 바꿀 수 없음 (승인/거절 API에서만 변경)

#### EventApprovalReq (승인/거절)
```
approval_status: ApprovalStatus         # APPROVED | REJECTED만 허용
reject_reason: str | none               # REJECTED일 때 필수
```

#### 승인 상태 전이 규칙
```
PENDING  → APPROVED   # 승인
PENDING  → REJECTED   # 거절
APPROVED → REJECTED   # 게시 중단
REJECTED → APPROVED   # 재승인
```
- 같은 상태로 변경, PENDING으로 되돌리기는 허용하지 않음
- APPROVED로 바뀌면 reject_reason은 none으로 초기화
- 상태가 바뀔 때마다 reviewed_at 갱신

## TourAPI Request 파라미터
TourAPI 공통으로 요청하는 객체 + 각 요청별로 필요한 파라미터 붙이기
값이 `none`인 파라미터는 요청에서 제외함 (빈 문자열로 보내지 않음)

#### TourApiCommonParams
```
numOfRows: int = 1000
pageNo: int = 1
MobileOS: str = "WEB"
MobileApp: str = "festa-box"
serviceKey: str                         # 환경변수에서 주입
_type: str = "json"
```

#### SearchFestivalParams (TourApiCommonParams 상속)
```
arrange: str = "C"                      # 수정일순
eventStartDate: str                     # YYYYMMDD, 조회 연도의 0101
eventEndDate: str                       # YYYYMMDD, 조회 연도의 1231
lDongRegnCd: str | none = none
lDongSignguCd: str | none = none
lclsSystm1: str = "EV"
```
- 한 번에 한 연도씩 조회함 (연도 순서는 Services 섹션 참고)
- 조회 연도 범위는 환경변수 SYNC_YEAR_RANGE로 설정 (필수값, 기본값 없음)
  - `.env.dev`, `.env.test`: 0 → 현재 연도만 (일일 한도 절약)
  - `.env.prod`: 3 → 현재 연도 ±3

#### DetailIntroParams (TourApiCommonParams 상속)
```
contentId: str
contentTypeId: int = 15
```

#### DetailImageParams (TourApiCommonParams 상속)
```
contentId: str
imageYN: str = "Y"
```

#### LdongCodeParams (TourApiCommonParams 상속)
```
lDongListYn: str = "Y"                  # 시도 + 시군구 전체 목록을 한 번에 조회
```

## TourAPI Response 파싱 객체

#### TourApiHeader
```
resultCode: str                         # 정상은 "0000", 에러는 "11"처럼 두 자리 → 끝 두 자리로 비교
resultMsg: str
```

#### TourApiBody[T]
```
items: list[T]                          # 결과가 없으면 TourAPI가 items를 "" 로 내려줌 → 빈 리스트로 변환
numOfRows: int
pageNo: int
totalCount: int
```

#### TourApiResponse[T]
```
header: TourApiHeader
body: TourApiBody[T] | none
```

#### FestivalItem (searchFestival2 item)
```
contentid: str
title: str
eventstartdate: str                     # YYYYMMDD
eventenddate: str                       # YYYYMMDD
addr1: str | none
addr2: str | none
lDongRegnCd: str
lDongSignguCd: str
modifiedtime: str                       # YYYYMMDDHHMMSS
```

#### IntroItem (detailIntro2 item)
```
contentid: str
agelimit: str | none
bookingplace: str | none
discountinfofestival: str | none
eventhomepage: str | none
eventplace: str | none
placeinfo: str | none
playtime: str | none
program: str | none
sponsor1: str | none
sponsor1tel: str | none
sponsor2: str | none
sponsor2tel: str | none
usetimefestival: str | none
```

#### ImageItem (detailImage2 item)
```
contentid: str
originimgurl: str                       # 원본 이미지 URL → EventImage.image_url
imgname: str | none                     # 이미지 이름, "포스터" 포함 시 EventImage.is_poster = true
```

#### LdongItem (ldongCode2 item)
```
lDongRegnCd: str
lDongRegnNm: str
lDongSignguCd: str
lDongSignguNm: str
```

#### TourApiError (내부 예외 객체)
```
endpoint: str                           # 예: searchFestival2
result_code: str                        # TourAPI resultCode / returnReasonCode
result_msg: str
params: dict                            # serviceKey 제외
```

# 기술 스택
uv, fastapi, pydantic, sqlalchemy, postgresql, pytest, web(html5, css, js)

# 개발 환경 분리
- 환경변수 파일을 개발용, 배포용, 테스트용으로 나눔 (모두 git에 올리지 않음)
  - `.env.dev`: 개발용 (개발 DB)
  - `.env.prod`: 배포용 (배포 DB)
  - `.env.test`: pytest 전용 (테스트 DB)
  - 환경변수 `APP_ENV`(dev | prod | test, 기본값 dev)로 읽을 파일을 선택
  - pytest 실행 시 `tests/conftest.py`에서 `APP_ENV=test`로 고정
- DB도 용도별로 나누고, 어느 DB를 쓸지는 각 파일의 `DATABASE_URL` 하나로 정함
  - 개발 DB: 로컬에서 서버를 띄워 확인할 때 사용 (`.env.dev`)
  - 테스트 DB: pytest 전용, 테스트마다 비우고 다시 채움 (`.env.test`)
  - 배포 DB: 배포 서버에서 사용 (`.env.prod`)

# API

## Client <-> Server
- 지역 목록 조회 `GET /api/regions` → RegionListRes
- 이벤트 목록 조회 (필수 요소들만) `GET /api/events` → EventListReq / EventListRes
  - sort가 없으면 시작일 → 제목 순 정렬, 없는 지역 코드면 REQ_INVALID_PARAM
- 지역별 이벤트 목록 조회 (필수 요소들만) `GET /api/regions/{sd_code}/events` → RegionEventListReq / EventListRes
  - 파라미터로 지역 코드 받기 (시도 코드만 있다면 시도 전체 조회, 시도코드와 시군구 코드 함께 있다면 해당 시군구의 이벤트 전체 조회)
  - 시도 코드는 경로, 시군구 코드는 쿼리 `sgg_code`로 받음 (예: `/api/regions/11/events?sgg_code=110`)
  - page, size, status, from_date, to_date, hide_ended, sort는 이벤트 목록 조회와 같음
  - 경로의 지역이 없으면 REGION_NOT_FOUND (404)
- 이벤트 상세 정보 조회 (이벤트 하나) `GET /api/events/{event_id}` → EventDetailRes
- 이벤트 추가 요청 (어드민 컨펌이 있어야 client 조회 가능) `POST /api/events` (201) → EventCreateReq / EventCreateRes
  - 없는 지역 코드면 REQ_INVALID_PARAM
  - 제목(대소문자/앞뒤 공백 무시) + 시작일 + 지역이 같은 이벤트가 있으면 EVENT_REQUEST_DUPLICATE (REJECTED 이벤트는 제외 → 거절된 이벤트는 다시 요청 가능)

## Admin <-> Server

### 어드민 인증 (임시: 패스워드 방식)
- 모든 Admin API 요청 헤더에 `X-Admin-Password` 포함
- 서버는 환경변수 `ADMIN_PASSWORD_HASH`(bcrypt 해시)와 비교, 평문 패스워드는 저장하지 않음
- 헤더 누락/불일치 시 401 ADMIN_UNAUTHORIZED
- 인증은 FastAPI dependency 하나로 분리 → 나중에 OAuth2 + JWT 도입 시 이 dependency만 교체
- 패스워드가 매 요청마다 전송되므로 HTTPS 환경에서만 사용
- 추후 OAuth2 + JWT 도입 시 상세 구현 (로그인 API, 토큰 만료, 권한 등)

### API
- 승인 대기 이벤트 목록 조회 `GET /api/admin/events` → AdminEventListReq / AdminEventListRes
  - 먼저 들어온 이벤트부터 (created_at 순)
- 이벤트 상세 조회 (승인 전 포함) `GET /api/admin/events/{event_id}` → AdminEventDetailRes
  - client 상세 API는 승인 전 이벤트를 404로 숨기므로, 승인 판단용으로 따로 둠
- 이벤트 수정 (내용만 수정) `PATCH /api/admin/events/{event_id}` → EventUpdateReq / AdminEventDetailRes
  - source = TOURAPI 이벤트는 다음 동기화 때 TourAPI 값으로 덮어써질 수 있음 (TourAPI 우선)
  - 보낸 필드만 수정, 수정 후 end_date < start_date거나 없는 지역 코드면 REQ_INVALID_PARAM
  - info는 보낸 항목만 수정, `info: null`이면 상세 정보 삭제
- 이벤트 승인/거절 (상태만 변경) `PATCH /api/admin/events/{event_id}/approval` → EventApprovalReq / EventApprovalRes

> 수정과 승인을 분리한 이유
> - 내용 수정과 상태 변경의 검증 규칙이 다름 (승인은 상태 전이 규칙, 거절 사유 필수 등)
> - 오타 수정 같은 단순 수정이 실수로 승인 상태를 바꾸는 일을 막음
> - 승인/거절 시각(reviewed_at)과 사유를 한 곳에서만 기록하므로 이력 관리가 명확함

## Server <-> DB
- region, event, event_image 추가
- event 수정
- event 승인 상태 변경

# Services
- DB가 비어있다면 TourAPI 조회하여 추가 (SyncJob.job_type = INITIAL)
  - 순서: REGION → FESTIVAL → INTRO → IMAGE
  - FESTIVAL 단계는 연도 단위로 조회: 현재 연도(KST) → +1 → -1 → +2 → -2 → +3 → -3
    - 가까운 연도부터 채워서, 중간에 이월되어도 쓸모 있는 데이터부터 확보
    - 범위는 SYNC_YEAR_RANGE (개발/테스트 0, 배포 3)
  - IMAGE 단계에서 imgname에 "포스터"가 포함된 이미지는 is_poster = true
- DB에 데이터가 있다면 매주 수요일(KST)마다 변경점 조회 후 수정 (SyncJob.job_type = WEEKLY)
  - 조회 연도 범위와 순서는 INITIAL과 같음
  - searchFestival2를 `arrange=C`(수정일순)로 조회
  - FestivalItem.modifiedtime > Event.modified_time 인 항목만 수정 대상
  - DB에 없는 contentid는 신규 추가
  - 덮어쓰기 규칙: TourAPI 값 우선
    - Event 내용 필드(title, 날짜, 주소, 지역 코드), EventInfo, EventImage는 TourAPI 값으로 덮어씀 (어드민 수정 내용 포함)
    - approval_status, reject_reason, reviewed_at은 서버에서 관리하는 값이므로 동기화로 바꾸지 않음 (어드민이 거절한 TourAPI 이벤트는 거절 상태 유지)
    - source = USER 이벤트는 동기화 대상이 아님
- 만약 일일 한도 초과하는 양이면 그 다음날로 넘기기 (연쇄적으로 그 다음날로도 넘길 수 있도록)
  - 남은 작업은 SyncQueue에 PENDING으로 남기고 SyncJob.status = DEFERRED, next_run_date = 다음날
  - FESTIVAL 단계에서 이월되면 아직 조회하지 않은 연도를 SyncJob.next_year에 저장
  - 다음날 실행 시 PENDING 항목부터 이어서 처리, 또 한도 초과면 같은 방식으로 다시 이월
- 새 작업은 바로 전 작업이 끝내지 못한 SyncQueue 항목(PENDING, FAILED)을 PENDING으로 이어받음 (중단/실패한 상세·이미지 조회를 다음 실행에서 다시 시도)
- 실행할 작업 결정 순서 (scripts/run_sync.py, 서버 기동 시 공통)
  1. 비정상 종료로 RUNNING이 남은 작업 → 이어서 실행
  2. DEFERRED 작업 → next_run_date가 됐을 때만 이어서 실행 (그 전에는 새 작업도 시작하지 않음)
  3. 이벤트가 없거나 마지막 INITIAL이 ABORTED/FAILED → INITIAL (요일 무관)
  4. 수요일(KST)이고 오늘 WEEKLY를 아직 안 했으면 → WEEKLY (서버 기동 시에는 WEEKLY 안 함)
- 서버 기동 시 동기화는 백그라운드 스레드에서 실행 (APP_ENV=test에서는 실행 안 함)

# Error
TourAPI + 서버 예외처리 통일

## 통일 에러 객체

#### ErrorRes (client에 내려주는 에러 응답)
```
code: str                               # 아래 표의 내부 코드
message: str                            # 사용자에게 보여줄 메시지
detail: dict | none                     # 필드 검증 오류 등 부가 정보
```

#### AppError (서버 내부 예외 기본 클래스)
```
code: str
http_status: int
message: str
source: str                             # TOURAPI | DB | REQUEST | SERVER | SYNC
detail: dict | none                     # ErrorRes.detail로 내려줄 부가 정보
cause: Exception | none
```

- client 요청은 DB만 조회하므로, TourAPI 에러는 주로 배치(동기화) 작업에서 발생 → 로그/알림 처리하고 client에는 노출하지 않음
- 모든 예외는 AppError로 변환 후 FastAPI 전역 exception handler에서 ErrorRes로 응답

## 처리 방식 범례
- **재시도**: 지수 백오프로 최대 3회 재시도, 실패 시 해당 건 스킵 후 다음 실행에서 다시 시도
- **이월**: 현재 진행 위치를 SyncQueue에 저장하고 다음날 이어서 실행 (연쇄 이월 가능)
- **중단+알림**: 동기화 작업 전체 중단, 관리자 확인 필요 (설정/키 문제)
- **스킵**: 해당 항목만 건너뛰고 로그 기록

## 1. TourAPI resultCode

| TourAPI 코드 | 내부 코드 | 의미 | 처리 |
|---|---|---|---|
| 00 | - | 정상 (실제 응답은 `0000`, 코드는 끝 두 자리로 비교) | - |
| 01 | TOUR_APPLICATION_ERROR | 어플리케이션 에러 | 재시도 |
| 02 | TOUR_DB_ERROR | TourAPI 측 DB 에러 | 재시도 |
| 03 | - | 데이터 없음 | 에러 아님, 빈 결과로 처리 |
| 04 | TOUR_HTTP_ERROR | HTTP 에러 | 재시도 |
| 05 | TOUR_TIMEOUT | 서비스 연결 실패 | 재시도 |
| 10 | TOUR_INVALID_PARAM | 잘못된 요청 파라미터 | 스킵 + 에러 로그 (코드 버그) |
| 11 | TOUR_MISSING_PARAM | 필수 파라미터 없음 | 스킵 + 에러 로그 (코드 버그) |
| 12 | TOUR_SERVICE_NOT_FOUND | 서비스 없음/폐기 | 중단+알림 |
| 20 | TOUR_ACCESS_DENIED | 서비스 접근 거부 | 중단+알림 |
| 21 | TOUR_KEY_TEMP_DISABLED | 일시적으로 사용 불가 키 | 이월 |
| 22 | TOUR_LIMIT_EXCEEDED | 일일 요청 한도 초과 | 이월 |
| 30 | TOUR_KEY_NOT_REGISTERED | 등록되지 않은 키 (인코딩 오류 포함) | 중단+알림 |
| 31 | TOUR_KEY_EXPIRED | 활용기간 만료 | 중단+알림 |
| 32 | TOUR_IP_NOT_ALLOWED | 등록되지 않은 IP | 중단+알림 |
| 33 | TOUR_UNSIGNED_CALL | 서명되지 않은 호출 | 중단+알림 |
| 99 | TOUR_UNKNOWN | 기타 에러 | 재시도 |

## 2. TourAPI 통신/파싱

| 내부 코드 | 상황 | 처리 |
|---|---|---|
| TOUR_CONN_TIMEOUT | 요청 타임아웃 | 재시도 |
| TOUR_CONN_FAILED | 연결 실패 (DNS, 네트워크) | 재시도 |
| TOUR_HTTP_5XX | HTTP 5xx 응답 | 재시도 |
| TOUR_HTTP_4XX | HTTP 4xx 응답 | 중단+알림 |
| TOUR_NON_JSON | 게이트웨이 에러 응답 (키/한도 오류). `OpenAPI_ServiceResponse.cmmMsgHeader` 형식이며 JSON 또는 XML, HTTP 403 등 상태와 무관 | 본문의 returnReasonCode를 읽어 1번 표로 매핑, 실패 시 TOUR_UNKNOWN |
| TOUR_PARSE_ERROR | JSON 디코딩 실패 | 재시도 |
| TOUR_SCHEMA_ERROR | 응답 구조 불일치 (header/body 누락 등) | 스킵 + 로그 |
| TOUR_ITEM_INVALID | 항목 필드 누락/형식 오류 (contentid 없음, 날짜가 YYYYMMDD 아님) | 해당 항목 스킵 + 로그 |
| TOUR_ITEM_DATE_RANGE | end_date < start_date | 해당 항목 스킵 + 로그 |
| TOUR_REGION_UNKNOWN | 이벤트의 지역 코드가 Region에 없음 | Region 재동기화 후 재시도, 그래도 없으면 스킵 |

## 3. Client 요청

| 내부 코드 | HTTP | 상황 |
|---|---|---|
| REQ_VALIDATION_ERROR | 422 | 요청 바디/쿼리 형식 오류 (FastAPI 검증 실패) |
| REQ_INVALID_PARAM | 400 | 형식은 맞지만 값이 잘못됨 (예: 없는 지역 코드, 시작일 > 종료일, size > 100, sd_code 없이 sgg_code만 전달) |
| EVENT_NOT_FOUND | 404 | 이벤트 없음 (PENDING/REJECTED 이벤트 포함) |
| REGION_NOT_FOUND | 404 | 지역 없음 |
| ROUTE_NOT_FOUND | 404 | 존재하지 않는 경로 |
| METHOD_NOT_ALLOWED | 405 | 허용되지 않은 메서드 |
| EVENT_REQUEST_DUPLICATE | 409 | 이미 존재하거나 요청된 이벤트를 다시 추가 요청 |
| EVENT_INVALID_STATUS_TRANSITION | 409 | 상태 전이 규칙에 없는 승인 상태 변경 (같은 상태로 변경, PENDING으로 되돌리기) |
| REJECT_REASON_REQUIRED | 400 | REJECTED로 변경하면서 reject_reason 없음 |
| ADMIN_UNAUTHORIZED | 401 | Admin API 요청에 X-Admin-Password 헤더가 없거나 패스워드 불일치 |

## 4. DB

| 내부 코드 | HTTP | 상황 | 처리 |
|---|---|---|---|
| DB_UNAVAILABLE | 503 | DB 연결 실패, 커넥션 풀 고갈 | client 요청: 503 응답 / 동기화: 재시도 |
| DB_TIMEOUT | 503 | 쿼리 타임아웃 | client 요청: 503 응답 / 동기화: 재시도 |
| DB_INTEGRITY_ERROR | 409 | UNIQUE/FK 위반 (content_id 중복, event_id + image_url 중복 등) | 동기화: 기존 데이터 유지하고 스킵 (upsert 처리) |
| DB_TRANSACTION_ERROR | 500 | 커밋/롤백 실패 | 롤백 후 해당 건 재시도 |

## 5. 동기화 서비스

| 내부 코드 | 상황 | 처리 |
|---|---|---|
| SYNC_ALREADY_RUNNING | 다른 프로세스가 동기화 실행 중 (PostgreSQL advisory lock을 잡지 못함) | 이번 실행 건너뜀. lock은 잡혔는데 RUNNING 작업이 남아 있으면 비정상 종료된 것이므로 그 작업을 이어서 실행 |
| SYNC_DEFERRED | 한도 초과로 다음날 이월 (에러가 아닌 상태값) | SyncQueue에 진행 위치 저장 후 종료 |
| SYNC_PARTIAL_FAILURE | 일부 항목만 실패 | 성공분 커밋, 실패 항목은 SyncQueue.status = FAILED |
| SYNC_ABORTED | 중단+알림 대상 에러 발생 | 작업 중단, 관리자 알림 |

## 6. 서버 공통

| 내부 코드 | HTTP | 상황 |
|---|---|---|
| CONFIG_ERROR | - | 서비스키, DB URL, ADMIN_PASSWORD_HASH 등 필수 환경변수 누락 (서버 기동 시 실패) |
| INTERNAL_ERROR | 500 | 처리되지 않은 모든 예외 (메시지는 일반 문구, 상세는 로그에만) |

# 프로젝트 폴더 구조

```
festa-box/
├── pyproject.toml
├── uv.lock
├── .env.dev
├── .env.prod
├── .env.test
├── README.md
├── CLAUDE.md
├── comment_guide.py
├── src/app/
│   ├── main.py
│   ├── core/
│   │   ├── config.py
│   │   ├── error_codes.py
│   │   ├── errors.py
│   │   └── auth.py
│   ├── db/
│   │   ├── base.py
│   │   └── session.py
│   ├── models/
│   │   ├── enums.py
│   │   ├── event.py
│   │   ├── region.py
│   │   └── sync.py
│   ├── schemas/
│   │   ├── region.py
│   │   ├── event.py
│   │   ├── admin.py
│   │   ├── common.py
│   │   └── error.py
│   ├── repositories/
│   │   ├── region_repo.py
│   │   ├── event_repo.py
│   │   └── sync_repo.py
│   ├── services/
│   │   ├── event_service.py
│   │   ├── admin_service.py
│   │   └── sync_service.py
│   ├── tourapi/
│   │   ├── schemas.py
│   │   ├── client.py
│   │   └── mapper.py
│   └── api/
│       ├── deps.py
│       └── routes/
│           ├── regions.py
│           ├── events.py
│           └── admin.py
├── web/
│   ├── index.html
│   ├── event.html
│   ├── request.html
│   ├── admin.html
│   ├── css/
│   │   └── style.css
│   └── js/
│       ├── api.js
│       ├── events.js
│       ├── event-detail.js
│       ├── request.js
│       └── admin.js
├── scripts/
│   ├── run_sync.py
│   └── fetch_tourapi_fixtures.py
└── tests/
```

## 루트
uv 프로젝트 설정과 환경변수 예시를 모아두는 곳

| 파일 | 역할 | 사용처 |
|---|---|---|
| pyproject.toml | 의존성(fastapi, sqlalchemy, httpx, bcrypt 등)과 프로젝트 메타데이터 | `uv sync`, `uv run` |
| uv.lock | 의존성 버전 고정 | `uv sync` |
| .env.dev / .env.prod / .env.test | 개발용/배포용/테스트용 환경변수 (DATABASE_URL, TOURAPI_SERVICE_KEY, ADMIN_PASSWORD_HASH, SYNC_YEAR_RANGE) | core/config.py, git에 올리지 않음 |
| README.md | 이 문서 | - |
| CLAUDE.md | Claude Code 작업 규칙 | - |
| comment_guide.py | 주석 작성 양식 | 모든 .py 파일 작성 시 참고 |

## src/app/
FastAPI 서버 코드 전체

| 파일 | 역할 | 사용처 |
|---|---|---|
| main.py | FastAPI 앱 생성, 라우터 등록, 전역 exception handler 등록, `web/`을 정적 파일로 서빙, 기동 시 테이블이 비어 있으면 INITIAL 동기화 실행 | `uv run fastapi dev` (엔트리포인트는 pyproject.toml의 `[tool.fastapi]`) |

## src/app/core/
앱 전역에서 쓰는 설정, 에러, 인증

| 파일 | 역할 | 사용처 |
|---|---|---|
| config.py | APP_ENV에 따라 `.env.dev`, `.env.prod`, `.env.test` 중 하나를 읽어 설정 객체로 제공, 필수값 누락 시 CONFIG_ERROR | 거의 모든 모듈 |
| error_codes.py | Error 섹션의 내부 코드와 HTTP 상태, 기본 메시지 정의 | errors.py, tourapi/client.py, services/ |
| errors.py | AppError 클래스, AppError/검증 오류/미처리 예외를 ErrorRes로 바꾸는 exception handler | main.py에서 등록, 각 계층에서 raise |
| auth.py | `X-Admin-Password` 헤더를 ADMIN_PASSWORD_HASH와 비교하는 dependency (OAuth2 + JWT 도입 시 이 파일만 교체) | api/routes/admin.py |

## src/app/db/
DB 연결 설정

| 파일 | 역할 | 사용처 |
|---|---|---|
| base.py | SQLAlchemy DeclarativeBase 정의 | models/ |
| session.py | engine, 세션 생성, 요청 단위 세션 dependency | api/deps.py, scripts/run_sync.py |

## src/app/models/
DB 객체 (SQLAlchemy ORM 모델)

| 파일 | 역할 | 사용처 |
|---|---|---|
| enums.py | DB에 저장되는 Enum (EventSource, ApprovalStatus, SyncJobType, SyncStatus, SyncStep, SyncQueueStatus) | models/, schemas/, services/ |
| event.py | Event, EventInfo, EventImage 테이블 | repositories/event_repo.py |
| region.py | Region 테이블 | repositories/region_repo.py |
| sync.py | SyncJob, SyncQueue 테이블 | repositories/sync_repo.py |

## src/app/schemas/
Client/Admin과 주고받는 객체 (Pydantic 모델)

| 파일 | 역할 | 사용처 |
|---|---|---|
| region.py | RegionRes, RegionListRes | api/routes/regions.py |
| event.py | EventStatus, EventRes, EventInfoRes, EventImageRes, EventListReq/Res, RegionEventListReq, EventDetailRes, EventInfoReq, EventCreateReq/Res | api/routes/events.py, services/event_service.py |
| admin.py | AdminEventListReq/Res, AdminEventRes, AdminEventDetailRes, EventUpdateReq, EventApprovalReq/Res | api/routes/admin.py, services/admin_service.py |
| common.py | PageReq(page, size 공통 검증), 검증 에러 type을 내부 코드로 만드는 함수(invalid_param 등) | schemas/event.py, schemas/admin.py |
| error.py | ErrorRes | core/errors.py |

## src/app/repositories/
Server <-> DB. SQL 쿼리만 담당하고 비즈니스 규칙은 넣지 않음

| 파일 | 역할 | 사용처 |
|---|---|---|
| region_repo.py | 지역 전체 조회, 지역 일괄 upsert, 코드 존재 확인 | event_service.py, sync_service.py |
| event_repo.py | 이벤트 목록(필터/페이지네이션)/상세 조회, 추가, 수정, 승인 상태 변경, content_id 기준 upsert, 이미지 교체 | event_service.py, admin_service.py, sync_service.py |
| sync_repo.py | SyncJob 생성/상태 변경, SyncQueue 추가/PENDING 조회/상태 변경, RUNNING 작업 존재 확인 | sync_service.py |

## src/app/services/
비즈니스 규칙

| 파일 | 역할 | 사용처 |
|---|---|---|
| event_service.py | EventStatus 계산(KST 기준), APPROVED 이벤트만 조회, 썸네일(is_poster) 선택, 추가 요청 검증 후 PENDING 저장 | api/routes/regions.py, api/routes/events.py |
| admin_service.py | 승인 대기 목록, 이벤트 수정 검증, 승인 상태 전이 규칙 검사, reject_reason/reviewed_at 처리 | api/routes/admin.py |
| sync_service.py | INITIAL/WEEKLY 동기화 흐름(REGION → FESTIVAL → INTRO → IMAGE), modifiedtime 비교, TourAPI 우선 덮어쓰기, 한도 초과 시 SyncQueue 이월 | main.py(기동 시), scripts/run_sync.py |

## src/app/tourapi/
TourAPI 연동. 다른 계층은 TourAPI 응답 형식을 몰라도 되도록 여기서 감쌈

| 파일 | 역할 | 사용처 |
|---|---|---|
| schemas.py | TourAPI Request 파라미터, Response 파싱 객체 (TourApiCommonParams, SearchFestivalParams, FestivalItem, ImageItem 등), items가 `""`일 때 빈 리스트 변환 | client.py, mapper.py |
| client.py | searchFestival2, detailIntro2, detailImage2, ldongCode2 호출, 페이지 순회, resultCode/통신 오류/XML 응답을 TourApiError와 내부 에러 코드로 변환 | sync_service.py |
| mapper.py | TourAPI 응답 객체를 DB 모델로 변환 (YYYYMMDD → date, imgname의 "포스터" → is_poster) | sync_service.py |

## src/app/api/
HTTP 엔드포인트. 요청 검증과 응답 변환만 하고 로직은 services에 맡김

| 파일 | 역할 | 사용처 |
|---|---|---|
| deps.py | DB 세션, 서비스 객체 주입용 dependency 모음 | routes/ |
| routes/regions.py | 지역 목록 조회, 지역별 이벤트 목록 조회 | main.py에서 등록 |
| routes/events.py | 이벤트 목록 조회, 상세 조회, 추가 요청 | main.py에서 등록 |
| routes/admin.py | 승인 대기 목록, 이벤트 수정, 승인/거절 (전부 auth.py dependency 적용) | main.py에서 등록 |

## web/
Client 화면 (html5, css, js). main.py가 정적 파일로 서빙

| 파일 | 역할 | 사용처 |
|---|---|---|
| index.html | 이벤트 목록 화면 (지역/상태/기간 필터, 페이지네이션) | 사용자 |
| event.html | 이벤트 상세 화면 | index.html에서 이동 |
| request.html | 이벤트 추가 요청 폼 | 사용자 |
| admin.html | 승인 대기 목록, 수정, 승인/거절 화면 | 관리자 |
| css/style.css | 공통 스타일 | 모든 html |
| js/api.js | fetch 공통 함수, ErrorRes 처리, admin 요청 시 X-Admin-Password 헤더 추가 | 나머지 js |
| js/events.js | 목록 조회와 렌더링 | index.html |
| js/event-detail.js | 상세 조회와 렌더링 | event.html |
| js/request.js | 추가 요청 폼 검증과 전송 | request.html |
| js/admin.js | 어드민 화면 동작 | admin.html |

## scripts/
서버와 별도로 실행하는 스크립트

| 파일 | 역할 | 사용처 |
|---|---|---|
| run_sync.py | 동기화 실행 진입점. DEFERRED 작업이 오늘 실행 대상이면 이어서 처리, 아니면 수요일일 때 WEEKLY 동기화 실행 | OS 스케줄러(cron 등)로 매일 1회 실행 |
| fetch_tourapi_fixtures.py | TourAPI를 실제로 호출(numOfRows=5, 약 6회)해서 원본 응답을 `tests/fixtures/tourapi/`에 저장 | 응답 형식이 바뀌었을 때 수동 실행 |

## tests/
src/app/ 구조를 그대로 따라 테스트 파일 배치 (예: tests/services/test_sync_service.py). TourAPI는 실제 호출하지 않고 응답을 고정값으로 대체, DB는 테스트 DB(`.env.test`의 DATABASE_URL)만 사용. `conftest.py`에서 APP_ENV=test로 고정

# TourAPI 참고용

#### Services
```
searchFestival2 -> 행사정보 조회
detailIntro2    -> 소개정보 조회 (상세정보2)
detailImage2    -> 이미지정보 조회 (상세정보4)
ldongCode2      -> 법정동 코드 조회
```

#### Errors
```
00  /   NORMAL_CODE (정상)
01  /   APPLICATION_ERROR (어플리케이션 에러)
02  /   DB_ERROR (데이터베이스 에러)
03  /   NODATA_ERROR
04  /   HTTP_ERROR (HTTP 에러)
05  /   SERVICETIMEOUT_ERROR (서비스 연결 실패 에러)
10  /   INVALID_REQUEST_PARAMETER_ERROR (잘못된 요청 파라미터 에러)
11  /   NO_MANDATORY_REQUEST_PARAMETERS_ERROR (필수 요청 파라미터가 없음)
12  /   NO_OPENAPI_DENIED_ERROR (해당 오픈API 서비스가 없거나 폐기됨)
20  /   SERVICES_ACCESS_DENIED_ERROR (서비스 접근 거부)
21  /   TEMPORARILY_DISABLE_THE_SERVICEKEY_ERROR (일시적으로 사용할 수 없는 서비스키)
22  /   LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR (서비스 요청 제한 횟수 초과 에러)
30  /   SERVICE_KEY_IS_NOT_REGISTERED_ERROR (등록되지 않은 서비스키)
31  /   DEADLINE_HAS_EXPIRED_ERROR (활용기간 만료)
32  /   UNREGISTERED_IP_ERROR (등록되지 않은 IP)
33  /   UNSIGNED_CALL_ERROR (서명되지 않은 호출)
99  /   UNKNOWN_ERROR (기타 에러)
```

#### 공통 요청
```
numOfRows = 1000
pageNo = 1
MobileOS = "WEB"
MobileApp = "festa-box"
serviceKey = serviceKey
_type = json
```

#### 공통 응답 (헤더, 바디)
```
__HEADER__
resultCode
resultMsg
__BODY__
numOfRows
pageNo
totalCount
```

#### searchFestival2: request
```
arrange = C
eventStartDate = YYYY0101 (조회 연도)
eventEndDate = YYYY1231 (조회 연도)
lDongRegnCd = none
lDongSignguCd = none
lclsSystm1 = EV
```

#### searchFestival2: response
```
contentid
addr1           # 주소
addr2           # 상세주소
eventstartdate  # 행사시작날짜
eventenddate    # 행사종료날짜
tel             # 전화번호
telname         # 전화번호명
title           # 제목
lDongRegnCd     # 시도코드
lDongSignguCd   # 시군구코드
modifiedtime    # 수정일
```

#### detailIntro2: request
```
contentId
contentTypeId = 15
```

#### detailIntro2: response
```
contentid
agelimit                # 나이 제한
bookingplace            # 예매처
discountinfofestival    # 할인정보
eventhomepage           # 행사홈페이지
eventplace              # 행사장소
placeinfo               # 행사장위치안내
playtime                # 공연시간
program                 # 행사프로그램
sponsor1                # 주최자정보
sponsor1tel             # 주최자연락처
sponsor2                # 주관사정보
sponsor2tel             # 주관사연락처
usetimefestival         # 이용요금
```

#### detailImage2: request
```
contentId
imageYN = "Y"
```

#### detailImage2: response
```
contentid
imgname         # 이미지이름
originimgurl    # 이미지링크
```

#### ldongCode2: request
```
lDongListYn = "Y"
```

#### ldongCode2: response
```
lDongRegnCd     # 시도코드
lDongRegnNm     # 시도이름
lDongSignguCd   # 시군구코드
lDongSignguNm   # 시군구이름
```

# 구현 단계

> 데이터가 있어야 API와 화면을 확인할 수 있으므로 동기화를 Client API보다 먼저 구현함

## 진행 방식 (테스트 전략)
- 아래 9단계를 한 번에 진행하지 않고, 각 단계를 작은 작업 단위로 세분화하여 진행
- 작업 단위마다 pytest 케이스를 작성하고, 통과하면 다음 작업으로 넘어감
- 테스트는 테스트 DB만 사용하고, TourAPI는 실제로 호출하지 않음 (저장해 둔 응답 고정값 사용)

## 1단계: 프로젝트 세팅
- 기술 스택: uv + fastapi, postgresql, pydantic, sqlalchemy, pytest
- 의존성 추가 (fastapi, sqlalchemy, psycopg, httpx, pydantic-settings, bcrypt, pytest)
- 개발 환경 분리: `.env.dev`, `.env.prod`, `.env.test`로 개발/배포/테스트 DB 분리 (개발 환경 분리 섹션 참고)
- `core/config.py`: APP_ENV에 따라 환경변수 파일 선택
- `db/session.py`로 PostgreSQL 연결
- `main.py`에 헬스체크 엔드포인트 하나만 두고 실행 확인
- pytest 실행 환경 구성 (테스트 DB 연결 fixture)
- **완료 기준**: `uv run fastapi dev` 실행 후 헬스체크 응답, 개발 DB/테스트 DB 연결 테스트 통과

## 2단계: 객체 스키마 정의
- DB 객체: `models/enums.py`, `models/region.py`, `models/event.py`, `models/sync.py`
- 서버 기동 시 테이블 생성
- Client/Admin Request, Response 스키마: `schemas/region.py`, `schemas/event.py`, `schemas/admin.py`
- **완료 기준**: 테스트 DB에 Region, Event, EventInfo, EventImage, SyncJob, SyncQueue 테이블과 PK/FK/UNIQUE 제약 생성 확인, 스키마 검증 규칙(size ≤ 100, end_date ≥ start_date 등) 테스트 통과

## 3단계: 공통 에러 처리
- `core/error_codes.py`, `core/errors.py`, `schemas/error.py` 작성
- `main.py`에 전역 exception handler 등록
- **완료 기준**: AppError, FastAPI 검증 오류, 미처리 예외가 모두 ErrorRes 형식으로 응답됨

## 4단계: TourAPI
- `tourapi/schemas.py`, `tourapi/client.py`, `tourapi/mapper.py` 작성
- resultCode, 통신 오류, XML 응답을 내부 에러 코드로 변환
- 개발 중에는 일일 한도를 아끼기 위해 numOfRows를 작게 두고, 받은 응답을 파일로 저장해 테스트용 고정값으로 재사용
- **완료 기준**: ldongCode2, searchFestival2, detailIntro2, detailImage2 각각 실제 호출 성공, 저장한 고정값으로 파싱/에러 매핑 테스트 통과

## 5단계: 동기화
- `repositories/region_repo.py`, `repositories/event_repo.py`, `repositories/sync_repo.py` 작성
- `services/sync_service.py`에 REGION → FESTIVAL → INTRO → IMAGE 흐름 구현
- DB가 비어 있는 경우 (INITIAL): 현재 연도 → +1 → -1 → +2 → -2 → +3 → -3 순서로 조회, `main.py` 기동 시 실행
- DB에 데이터가 있는 경우 (WEEKLY): 매주 수요일마다 modifiedtime 비교로 변경분만 수정, TourAPI 우선 덮어쓰기 규칙 적용 (승인 관련 값은 유지)
- 공통: 일일 한도 초과(21, 22) 시 남은 작업을 SyncQueue에 저장하고 다음 날로 이월 (연쇄 이월 가능)
- RUNNING 작업이 있으면 새 실행 건너뜀
- `scripts/run_sync.py` 작성 후 cron에 매일 1회 등록
- **완료 기준**: 빈 DB에서 연도 순서대로 데이터가 채워짐, 한도 초과를 강제로 발생시켰을 때 다음 실행에서 이어서 처리됨, 연쇄 이월 동작 확인

## 6단계: Client API 구현
- `services/event_service.py`: EventStatus 계산(KST), APPROVED만 조회, 썸네일 선택, 추가 요청 저장
- `api/deps.py`, `api/routes/regions.py`, `api/routes/events.py` 작성
- **완료 기준**: 지역 목록, 이벤트 목록(필터/페이지네이션), 상세 조회, 추가 요청이 정의한 스키마대로 응답됨, `/docs`에서 확인

## 7단계: Admin API 구현
- `core/auth.py` 패스워드 인증 dependency 작성
- `services/admin_service.py`, `api/routes/admin.py` 작성
- 승인 상태 전이 규칙, 거절 사유 필수 검사 적용
- **완료 기준**: 패스워드 없이 호출 시 401, 승인 후 Client 목록에 노출, 잘못된 상태 전이 시 409

## 8단계: Web 디자인
- `js/api.js` 공통 fetch 함수와 에러 표시
- `index.html` + `events.js` → `event.html` + `event-detail.js` → `request.html` + `request.js` → `admin.html` + `admin.js` 순서로 구현
- **완료 기준**: 브라우저에서 목록 조회, 상세 보기, 추가 요청, 어드민 승인까지 한 흐름으로 동작

## 9단계: 테스트 및 마무리
- 단계별로 작성한 테스트 외에 전체 흐름(동기화 → 조회 → 추가 요청 → 승인) 통합 테스트 작성
- README에 실행 방법(환경변수 설정, 서버 실행, cron 등록) 추가
- `.env.prod`로 배포 DB 연결 확인
