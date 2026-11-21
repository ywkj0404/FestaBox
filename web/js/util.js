// =============================================================================
// js/util.js
// 역할: 화면이나 서버와 무관한 도우미 함수 (날짜 포맷, 데이터 가공, 주소 처리, 디바운스)
//       DOM을 바꾸거나 API를 호출하지 않음
// 사용처: api.js, ui.js, app.js
// =============================================================================

import { DEFAULT_HIDE_ENDED, DEFAULT_SORT } from "./config.js";

// ---- 날짜 ----

/** "2026-11-01" → "2026.11.01" */
export function formatDate(isoDate) {
  return isoDate.replaceAll("-", ".");
}

/** 오늘 날짜 "2026-11-20" (사용자 컴퓨터의 시간대 기준)
 *  toISOString()은 UTC 기준이라 한국 시간 새벽 0~9시에 하루 전 날짜가 나옴 → 직접 조립 */
export function todayIso() {
  const d = new Date();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

// ---- 요청 파라미터 ----

/** 값이 비어 있는(undefined, null, "") 파라미터 제거
 *  axios는 undefined/null은 알아서 빼지만, ""는 "?sd_code=" 처럼 보내므로 직접 제거 */
export function cleanParams(params) {
  return Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""),
  );
}

// ---- 지역 데이터 ----

/**
 * 평평한 지역 목록을 시도별로 묶음
 *   [{ sd_code, sd_name, sgg_code, sgg_name }, ...]
 *   → [{ sdCode, sdName, sggs: [{ sggCode, sggName }, ...] }, ...]
 * Map을 쓰는 이유: 넣은 순서가 유지됨 → 서버가 정렬해 준 순서 그대로
 */
export function groupRegions(items) {
  const bySd = new Map();
  for (const r of items) {
    if (!bySd.has(r.sd_code)) {
      bySd.set(r.sd_code, { sdCode: r.sd_code, sdName: r.sd_name, sggs: [] });
    }
    bySd.get(r.sd_code).sggs.push({ sggCode: r.sgg_code, sggName: r.sgg_name });
  }
  return [...bySd.values()];
}

/**
 * 시도·시군구 코드로 실제 지역 정보를 찾음
 * 없는 코드(직접 고친 주소, 사라진 지역 등)면 전체 지역으로 처리
 * @param {Map} regionsBySd - 시도코드 → 시도 정보
 * @returns {{ sdCode, sggCode, sdName, sggName, label }}
 */
export function resolveRegion(regionsBySd, sdCode, sggCode) {
  const region = sdCode ? regionsBySd.get(sdCode) : null;
  if (!region) {
    return { sdCode: null, sggCode: null, sdName: null, sggName: null, label: "전체 지역" };
  }
  const sgg = sggCode ? region.sggs.find((s) => s.sggCode === sggCode) : null;
  return {
    sdCode: region.sdCode,
    sggCode: sgg ? sgg.sggCode : null,
    sdName: region.sdName,
    sggName: sgg ? sgg.sggName : null,
    label: sgg ? `${region.sdName} ${sgg.sggName}` : region.sdName,
  };
}

// ---- 주소(URL) ----

/**
 * 현재 주소에서 목록 상태를 모두 읽음
 *   ?sd=11&sgg=110&sort=date_asc&hideEnded=0
 *   hideEnded: 기본이 ON이라 주소에는 끈 경우(0)만 남김
 */
export function readStateFromUrl() {
  const params = new URLSearchParams(location.search);
  return {
    sdCode: params.get("sd"),
    sggCode: params.get("sgg"),
    sort: parseSort(params.get("sort")),
    hideEnded: params.has("hideEnded") ? params.get("hideEnded") !== "0" : DEFAULT_HIDE_ENDED,
  };
}

/**
 * 현재 주소를 바탕으로 일부 파라미터만 바꾼 새 주소를 만듦
 * 값이 null/undefined/""이면 그 파라미터를 지움
 *   buildUrl({ sd: "11", sgg: null, event: null })
 */
export function buildUrl(changes) {
  const url = new URL(location.href);
  for (const [key, value] of Object.entries(changes)) {
    if (value === undefined || value === null || value === "") {
      url.searchParams.delete(key);
    } else {
      url.searchParams.set(key, value);
    }
  }
  return url;
}

// ---- 정렬 ----

/** { key: "date", order: "asc" } → "date_asc" (기본순이면 null → 주소/요청에서 빠짐) */
export function sortToParam(sort) {
  return sort.key === "default" ? null : `${sort.key}_${sort.order}`;
}

/** "date_asc" → { key: "date", order: "asc" } (모르는 값이면 기본순) */
export function parseSort(param) {
  const match = /^(date|title)_(asc|desc)$/.exec(param ?? "");
  return match ? { key: match[1], order: match[2] } : { ...DEFAULT_SORT };
}

/**
 * 정렬 버튼을 눌렀을 때 다음 정렬 상태
 *   기본순            → 기본순
 *   다른 정렬 버튼    → 그 정렬의 내림차순
 *   같은 정렬 버튼    → 방향 전환 (desc ↔ asc)
 */
export function nextSort(current, key) {
  if (key === "default") return { ...DEFAULT_SORT };
  if (current.key === key) return { key, order: current.order === "desc" ? "asc" : "desc" };
  return { key, order: "desc" };
}

/** 두 정렬 상태가 같은지 */
export function isSameSort(a, b) {
  return a.key === b.key && a.order === b.order;
}

// ---- 기타 ----

/**
 * 연속 호출을 묶어서 마지막 호출만 실행 (wait ms 동안 추가 호출이 없을 때)
 * 예: 창 크기 조절, 검색어 입력처럼 짧은 시간에 여러 번 발생하는 이벤트
 */
export function debounce(fn, wait = 300) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}