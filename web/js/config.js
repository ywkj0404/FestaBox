// =============================================================================
// js/config.js
// 역할: 설정값 모음 (주소, 크기, 화면 문구). 환경이나 정책이 바뀌면 이 파일만 수정
// 사용처: api.js, ui.js, app.js
// =============================================================================

// ---- API ----
// API 서버 주소 (화면과 다른 포트에서 띄우므로 전체 주소 지정)
// 화면과 API를 같은 서버에서 제공하게 되면 location.origin 으로 변경
export const API_BASE_URL = "http://localhost:8000";
export const API_TIMEOUT_MS = 10_000;

// API 경로
export const API_PATHS = {
  regions: "/api/regions",
  events: "/api/events",
};

// ---- 목록 ----
export const EVENT_PAGE_SIZE = 40;   // 한 번에 불러올 행사 수

// 무한 스크롤: 목록 끝이 화면 아래 이만큼 거리 안에 들어오면 다음 페이지를 미리 요청
// (IntersectionObserver의 rootMargin은 px 또는 %만 받으므로 rem 대신 px 사용)
export const INFINITE_SCROLL_MARGIN = "600px";

// ---- 화면 문구 ----
// 행사 상태 코드 → 배지 문구
export const STATUS_LABEL = {
  UPCOMING: "예정",
  ONGOING: "진행 중",
  ENDED: "종료",
};

// ---- 정렬 / 필터 기본값 ----
// key: "default" | "date" | "title", order: null(기본순) | "desc" | "asc"
export const DEFAULT_SORT = { key: "default", order: null };
export const DEFAULT_HIDE_ENDED = true;   // 종료된 행사 숨기기 기본 ON

// 정렬 이름 (화면 낭독기용 버튼 설명에 사용)
export const SORT_LABEL = {
  default: "기본순",
  date: "날짜순",
  title: "이름순",
};