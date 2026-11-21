// =============================================================================
// js/api.js
// 역할: 서버 통신 (axios)
//       - 공통 설정(주소, 타임아웃, 헤더)을 가진 axios 인스턴스
//       - 응답 인터셉터에서 모든 실패를 ApiError(code, message, detail) 하나로 통일
//       - API별 호출 함수: JS 이름(sdCode) ↔ API 파라미터 이름(sd_code) 변환은 여기서만
// 사용처: app.js
// =============================================================================

// 번들러 없이 브라우저에서 바로 쓰는 ES 모듈 버전 (버전 고정)
import axios from "https://cdn.jsdelivr.net/npm/axios@1.7.9/dist/esm/axios.min.js";

import { API_BASE_URL, API_PATHS, API_TIMEOUT_MS } from "./config.js";
import { cleanParams, sortToParam, todayIso } from "./util.js";

/** 서버 에러 응답을 담는 예외 (catch에서 error.code로 분기 가능) */
export class ApiError extends Error {
  constructor(status, body) {
    super(body.message);
    this.status = status;           // HTTP 상태 (네트워크 오류·타임아웃이면 0)
    this.code = body.code;          // 서버 에러 코드 (예: EVENT_NOT_FOUND)
    this.detail = body.detail ?? null;
  }
}

const http = axios.create({
  baseURL: API_BASE_URL,
  timeout: API_TIMEOUT_MS,
  headers: { Accept: "application/json" },
});

/**
 * 응답 인터셉터: 실패를 원인별로 ApiError로 바꿈
 * → 호출하는 쪽은 axios 에러 구조를 몰라도 error.code, error.message만 보면 됨
 */
http.interceptors.response.use(
  (response) => response,
  (error) => {
    // 1) 서버가 에러 상태(4xx, 5xx)로 응답: 서버의 에러 응답 본문 사용
    if (error.response) {
      const body = error.response.data;
      const isErrorRes = body && typeof body === "object" && "code" in body;
      return Promise.reject(new ApiError(
        error.response.status,
        isErrorRes ? body : { code: "INTERNAL_ERROR", message: "알 수 없는 오류가 발생했습니다." },
      ));
    }
    // 2) 시간 초과
    if (error.code === "ECONNABORTED") {
      return Promise.reject(new ApiError(0, { code: "TIMEOUT", message: "서버 응답이 너무 늦습니다." }));
    }
    // 3) 응답 자체가 없음 (서버 꺼짐, 네트워크 끊김)
    return Promise.reject(new ApiError(0, { code: "NETWORK_ERROR", message: "서버에 연결할 수 없습니다." }));
  },
);

/** GET 요청 공통 (빈 파라미터 제거 후 요청, 응답 JSON 반환) */
async function get(path, params = {}) {
  const response = await http.get(path, { params: cleanParams(params) });
  return response.data;
}

// =============================================================================
// API별 호출 함수
// =============================================================================

/** 지역 목록 → { items: [{ sd_code, sd_name, sgg_code, sgg_name }] } */
export function fetchRegions() {
  return get(API_PATHS.regions);
}

/**
 * 행사 목록 → { items: [...], page, size, total_count }
 * @param {object} query - { sdCode, sggCode, sort, hideEnded, page, size }
 *
 * 화면 상태 → API 파라미터 변환 (API 형식이 다르면 여기만 수정)
 *   sort      → sort=date_desc 등 (기본순이면 보내지 않음)
 *   hideEnded → from_date=오늘 (종료일이 오늘 이후 = 아직 끝나지 않은 행사만)
 */
export function fetchEvents({ sdCode, sggCode, sort, hideEnded, page, size }) {
  return get(API_PATHS.events, {
    sd_code: sdCode,
    sgg_code: sggCode,
    sort: sortToParam(sort),
    from_date: hideEnded ? todayIso() : null,
    page,
    size,
  });
}