// =====================================================================================
// web/api.js
// 서버 API 호출(axios)과 받아온 데이터 보관
// - 받아온 응답은 state에 저장 (화면 그리기는 render.js에서 담당)
// - 에러 응답(ErrorRes)은 ApiError로 바꿔서 throw
// - 어드민 요청에는 X-Admin-Password 헤더를 붙임
//
// index.js 등 페이지 스크립트에서 사용
// =====================================================================================

// 빌드 도구 없이 브라우저에서 바로 쓰도록 CDN의 ES 모듈 빌드 사용 (package.json과 같은 버전)
import axios from 'https://cdn.jsdelivr.net/npm/axios@1.21.1/dist/esm/axios.min.js';

// API 요청 객체 (화면과 API를 같은 서버에서 서빙하므로 상대 경로)
const http = axios.create({ baseURL: '/api', timeout: 10000 });

// 받아온 데이터 보관 (필터/페이지를 바꿀 때 덮어씀)
export const state = {
    regions: [],                                                // RegionRes 목록
    events: { items: [], page: 1, size: 20, total_count: 0 },   // EventListRes
    eventDetail: null,                                          // EventDetailRes
    adminEvents: { items: [], page: 1, size: 20, total_count: 0 },  // AdminEventListRes
    adminEventDetail: null,                                     // AdminEventDetailRes
};

// 어드민 패스워드 (새로고침하면 사라지도록 메모리에만 보관)
let adminPassword = null;

/**
 * 서버 에러 응답(ErrorRes)을 담는 에러 객체
 * status: HTTP 상태 (서버에 연결하지 못하면 0)
 * code: Error 섹션의 내부 코드 (예: EVENT_NOT_FOUND)
 * message: 사용자에게 보여줄 메시지
 * detail: 필드 검증 오류 등 부가 정보
 */
export class ApiError extends Error {
    constructor(status, code, message, detail = null) {
        super(message);
        this.name = 'ApiError';
        this.status = status;
        this.code = code;
        this.detail = detail;
    }
}

/**
 * (axios 에러) -> ApiError
 * 응답 본문이 ErrorRes면 그대로 담고, 응답이 없으면 연결 실패로 처리
 */
function toApiError(error) {
    const res = error.response;
    if (res && res.data && res.data.code) {
        return new ApiError(res.status, res.data.code, res.data.message, res.data.detail);
    }
    if (res) {
        return new ApiError(res.status, 'HTTP_ERROR', '요청을 처리하지 못했습니다');
    }
    return new ApiError(0, 'NETWORK_ERROR', '서버에 연결할 수 없습니다');
}

// 모든 에러 응답을 ApiError로 바꿔서 호출한 쪽으로 전달
http.interceptors.response.use(
    (res) => res,
    (error) => Promise.reject(toApiError(error)),
);

/**
 * (params) -> params
 * 값이 비어 있는 쿼리 파라미터 제거 (빈 문자열을 보내면 서버 검증에 걸림)
 */
function cleanParams(params) {
    return Object.fromEntries(
        Object.entries(params).filter(([, v]) => v !== null && v !== undefined && v !== ''),
    );
}

// ---- client API ----

/**
 * () -> RegionRes[]
 * 지역 전체 목록을 받아 state.regions에 저장
 */
export async function fetchRegions() {
    const { data } = await http.get('/regions');
    state.regions = data.items;
    return state.regions;
}

/**
 * (params) -> EventListRes
 * 이벤트 목록을 받아 state.events에 저장
 * params: { page, size, sd_code, sgg_code, status, from_date, to_date } (모두 선택)
 */
export async function fetchEvents(params = {}) {
    const { data } = await http.get('/events', { params: cleanParams(params) });
    state.events = data;
    return state.events;
}

/**
 * (sdCode, params) -> EventListRes
 * 지역별 이벤트 목록을 받아 state.events에 저장
 * params: { sgg_code, page, size, status, from_date, to_date } (모두 선택)
 */
export async function fetchRegionEvents(sdCode, params = {}) {
    const url = `/regions/${encodeURIComponent(sdCode)}/events`;
    const { data } = await http.get(url, { params: cleanParams(params) });
    state.events = data;
    return state.events;
}

/**
 * (eventId) -> EventDetailRes
 * 이벤트 상세 정보를 받아 state.eventDetail에 저장
 */
export async function fetchEventDetail(eventId) {
    const { data } = await http.get(`/events/${encodeURIComponent(eventId)}`);
    state.eventDetail = data;
    return state.eventDetail;
}

/**
 * (body) -> EventCreateRes
 * 이벤트 추가 요청 (어드민 승인 전까지는 목록에 나오지 않음)
 * body: { title, start_date, end_date, lDongRegnCd, lDongSignguCd,
 *         addr1, addr2, info, image_urls, poster_url }
 */
export async function createEvent(body) {
    const { data } = await http.post('/events', body);
    return data;
}

// ---- admin API ----

/**
 * (password) -> void
 * 이후 어드민 요청에 사용할 패스워드 저장
 */
export function setAdminPassword(password) {
    adminPassword = password;
}

/**
 * () -> { headers }
 * 어드민 요청에 붙일 인증 헤더
 */
function adminConfig() {
    return { headers: { 'X-Admin-Password': adminPassword ?? '' } };
}

/**
 * (params) -> AdminEventListRes
 * 어드민 이벤트 목록을 받아 state.adminEvents에 저장
 * params: { page, size, approval_status(기본 PENDING), source } (모두 선택)
 */
export async function fetchAdminEvents(params = {}) {
    const { data } = await http.get('/admin/events', {
        ...adminConfig(),
        params: cleanParams(params),
    });
    state.adminEvents = data;
    return state.adminEvents;
}

/**
 * (eventId) -> AdminEventDetailRes
 * 승인 전 이벤트를 포함한 상세 정보를 받아 state.adminEventDetail에 저장
 */
export async function fetchAdminEventDetail(eventId) {
    const url = `/admin/events/${encodeURIComponent(eventId)}`;
    const { data } = await http.get(url, adminConfig());
    state.adminEventDetail = data;
    return state.adminEventDetail;
}

/**
 * (eventId, body) -> AdminEventDetailRes
 * 이벤트 내용 수정 (보낸 필드만 수정), 결과를 state.adminEventDetail에 저장
 */
export async function updateEvent(eventId, body) {
    const url = `/admin/events/${encodeURIComponent(eventId)}`;
    const { data } = await http.patch(url, body, adminConfig());
    state.adminEventDetail = data;
    return data;
}

/**
 * (eventId, approvalStatus, rejectReason) -> EventApprovalRes
 * 이벤트 승인('APPROVED') 또는 거절('REJECTED', 사유 필수)
 */
export async function changeApproval(eventId, approvalStatus, rejectReason = null) {
    const url = `/admin/events/${encodeURIComponent(eventId)}/approval`;
    const body = { approval_status: approvalStatus, reject_reason: rejectReason };
    const { data } = await http.patch(url, body, adminConfig());
    return data;
}
