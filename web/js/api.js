// =====================================================================================
// web/js/api.js
// 서버 API 통신 (axios), 응답 데이터 반환과 에러 형식 통일
//
// js/app.js에서 사용
// =====================================================================================

import axios from "https://cdn.jsdelivr.net/npm/axios@1.7.9/dist/esm/axios.min.js";

// 공통 axios 인스턴스 (서버 주소, 요청 제한 시간)
const client = axios.create({
  baseURL: "http://localhost:8000/api",
  timeout: 10000,
});



// ---- schema ----
/**
 * ApiError
 * 서버 ErrorRes(code, message, detail)를 담는 에러 객체
 * 요청 실패 시 throw되며, 화면에서 err.message로 안내 문구 표시
 */
export class ApiError extends Error {
  constructor(code, message, status = null, detail = null) {
    super(message);
    this.name = "ApiError";
    this.code = code;       // 서버 내부 에러 코드 (예: EVENT_NOT_FOUND)
    this.status = status;   // HTTP 상태 코드, 응답이 없으면 null
    this.detail = detail;   // 필드 검증 오류 등 부가 정보
  }
}

/**
 * (err: AxiosError) -> ApiError
 * axios 에러를 ApiError로 변환
 */
function to_api_error(err) {
  const res = err.response;   // 서버 응답 (통신 실패면 없음)

  // 서버가 ErrorRes 형식으로 응답한 경우
  if (res && res.data && res.data.code) {
    const { code, message, detail } = res.data;
    return new ApiError(code, message, res.status, detail ?? null);
  }

  // 응답은 있지만 ErrorRes 형식이 아닌 경우
  if (res) {
    return new ApiError("UNKNOWN", "요청을 처리하지 못했습니다.", res.status);
  }

  // 서버에 연결하지 못한 경우 (서버 꺼짐, 시간 초과 등)
  return new ApiError("NETWORK_ERROR", "서버에 연결할 수 없습니다.");
}

/**
 * (path: str, params: object | undefined) -> Promise<object>
 * GET 요청 후 응답 데이터 반환, 실패 시 ApiError throw
 */
async function get(path, params) {
  try {
    const res = await client.get(path, { params });
    return res.data;
  } catch (err) {
    throw to_api_error(err);
  }
}

/**
 * ({ from_year, to_year, sort, hide_ended, status, page, size }) -> object
 * 이벤트 목록 조회 쿼리 파라미터 생성 (EventListReq)
 * 조회 기간은 연 단위: 시작 연도 1월 1일 ~ 종료 연도 12월 31일
 * 값이 없는 항목(undefined, null)은 axios가 쿼리에서 제외
 */
function build_event_params({
  from_year,
  to_year,
  sort,
  hide_ended,
  status,
  page = 1,
  size = 20,
} = {}) {
  return {
    page,
    size,
    status,
    sort,         // 없으면 서버 기본 정렬 (시작일 → 제목)
    hide_ended,
    from_date: from_year ? `${from_year}-01-01` : undefined,
    to_date: to_year ? `${to_year}-12-31` : undefined,
  };
}


// ---- request ----
/**
 * () -> Promise<RegionListRes>
 * 지역 목록 조회: GET [/regions]
 */
export function get_regions() {
  return get("/regions");
}

/**
 * (options: object) -> Promise<EventListRes>
 * 이벤트 목록 조회: GET [/events]
 * options는 build_event_params 참고
 */
export function get_events(options) {
  return get("/events", build_event_params(options));
}

/**
 * (sd_code: str, sgg_code: str | null, options: object) -> Promise<EventListRes>
 * 지역별 이벤트 목록 조회: GET [/regions/{sd_code}/events]
 * sgg_code가 없으면 시도 전체, 있으면 해당 시군구만 조회
 */
export function get_events_by_region(sd_code, sgg_code, options) {
  const params = { ...build_event_params(options), sgg_code };
  return get(`/regions/${encodeURIComponent(sd_code)}/events`, params);
}

/**
 * (event_id: str) -> Promise<EventDetailRes>
 * 이벤트 상세 정보 조회: GET [/events/{event_id}]
 */
export function get_event_info(event_id) {
  return get(`/events/${encodeURIComponent(event_id)}`);
}