// =============================================================================
// js/api.js
// 역할: 서버 API 호출 공통 함수 (axios 사용)
//       - 공통 설정(기본 주소, 타임아웃, 헤더)을 가진 axios 인스턴스 하나를 만들어 공유
//       - 응답 인터셉터에서 모든 실패를 ApiError(code, message, detail) 하나로 통일
//       - 빈 값 파라미터는 빼고 요청
// 사용처: sidebar.js, (이후) 행사 목록·상세
// =============================================================================

// 번들러 없이 브라우저에서 바로 쓰는 ES 모듈 버전 (버전을 고정해 갑자기 바뀌지 않게 함)
import axios from "https://cdn.jsdelivr.net/npm/axios@1.7.9/dist/esm/axios.min.js";

/** 서버 에러 응답을 담는 예외 (catch에서 error.code로 분기 가능) */
export class ApiError extends Error {
  constructor(status, body) {
    super(body.message);
    this.status = status;           // HTTP 상태 (네트워크 오류·타임아웃이면 0)
    this.code = body.code;          // 서버 에러 코드 (예: EVENT_NOT_FOUND)
    this.detail = body.detail ?? null;
  }
}

/**
 * 공통 설정을 가진 axios 인스턴스
 * - baseURL: 화면과 같은 서버 ("/api/regions"처럼 경로만 쓰면 됨)
 * - timeout: 10초 안에 응답이 없으면 실패 처리
 */
const http = axios.create({
  baseURL: location.origin,
  timeout: 10_000,
  headers: { Accept: "application/json" },
});

/**
 * 응답 인터셉터: 모든 응답이 호출한 쪽으로 돌아가기 전에 거치는 곳
 *   성공(2xx) → 그대로 통과
 *   실패      → 원인별로 ApiError로 바꿔서 던짐
 *               → 호출하는 쪽은 axios 에러 구조를 몰라도 error.code, error.message만 보면 됨
 */
http.interceptors.response.use(
  (response) => response,
  (error) => {
    // 1) 서버가 응답은 했지만 에러 상태(4xx, 5xx): 서버의 에러 응답 본문을 그대로 사용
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

/** 값이 비어 있는 파라미터 제거
 *  axios는 undefined/null 파라미터는 알아서 빼지만, 빈 문자열("")은 "?sd_code=" 처럼 보내므로 직접 제거 */
function cleanParams(params) {
  return Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""),
  );
}

/**
 * GET 요청
 * @param {string} path   - "/api/regions" 처럼 서버 경로
 * @param {object} params - 쿼리 파라미터 (값이 비어 있으면 보내지 않음)
 * @returns {Promise<any>} 응답 JSON (axios의 response.data)
 */
export async function apiGet(path, params = {}) {
  const response = await http.get(path, { params: cleanParams(params) });
  return response.data;
}