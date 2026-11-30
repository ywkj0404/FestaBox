// =====================================================================================
// web/js/util.js
// api 응답 데이터 가공
//
// js/app.js에서 사용
// =====================================================================================

/**
 * (items: RegionRes[]) -> [{ sd_code, sd_name, sggs: [{ sgg_code, sgg_name }] }]
 * 평평한 지역 목록을 시도별로 묶음 (서버 정렬 순서 유지)
 */
export function group_regions(items) {
  const map = new Map();   // sd_code -> 시도 객체, Map은 넣은 순서를 유지

  for (const r of items) {
    if (!map.has(r.sd_code)) {
      map.set(r.sd_code, { sd_code: r.sd_code, sd_name: r.sd_name, sggs: [] });
    }
    map.get(r.sd_code).sggs.push({ sgg_code: r.sgg_code, sgg_name: r.sgg_name });
  }

  return [...map.values()];
}

// 이벤트 진행 상태(EventStatus) → 화면 표시 문구
export const STATUS_LABEL = {
  UPCOMING: "예정",
  ONGOING: "진행 중",
  ENDED: "종료",
};

/**
 * (date: str "YYYY-MM-DD") -> str "YYYY.MM.DD"
 * 날짜 표시 형식 변환
 */
export function format_date(date) {
  return date.replaceAll("-", ".");
}

/**
 * (start: str, end: str) -> str
 * 이벤트 기간 문구 (시작일과 종료일이 같으면 하루만 표시)
 */
export function format_period(start, end) {
  if (start === end) return format_date(start);
  return `${format_date(start)} ~ ${format_date(end)}`;
}

/**
 * (html: str | null) -> str
 * TourAPI 값에 섞인 HTML 태그를 지우고 글자만 남김 (<br>은 줄바꿈으로 살림)
 * DOMParser로 만든 문서는 화면에 붙지 않으므로 스크립트가 실행되지 않음
 */
export function html_to_text(html) {
  if (!html) return "";
  const with_breaks = html.replace(/<br\s*\/?>/gi, "\n");   // <br> → 줄바꿈
  const doc = new DOMParser().parseFromString(with_breaks, "text/html");
  return doc.body.textContent.trim();
}

/**
 * (html: str | null) -> str | null
 * 값 안의 링크 주소 찾기 (<a href> 우선, 없으면 글자 속 http 주소), http(s)만 허용
 */
export function extract_url(html) {
  if (!html) return null;
  const doc = new DOMParser().parseFromString(html, "text/html");
  const href = doc.querySelector("a[href]")?.getAttribute("href");   // <a> 링크
  const url = href ?? html.match(/https?:\/\/[^\s<>"']+/)?.[0];     // 글자 속 주소
  return url && /^https?:\/\//i.test(url) ? url : null;
}
