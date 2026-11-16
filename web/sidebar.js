// =============================================================================
// js/sidebar.js
// 역할: 사이드바 지역 목록
//       - 지역 API를 불러와 시도별로 묶고, 템플릿을 복제해 시도 항목을 그림
//       - 펼치기 버튼(+) 클릭 시 aria-expanded 전환 (CSS가 아이콘을 45도 회전)
// 사용처: main.js
// =============================================================================

import { apiGet } from "./api.js";

// 지역 목록 API 주소 (서버 경로가 다르면 여기만 수정)
const REGIONS_PATH = "http://localhost:8000/api/regions";

/**
 * 평평한 지역 목록을 시도별로 묶음
 *   응답 items: [{ sd_code, sd_name, sgg_code, sgg_name }, ...]
 *   → [{ sdCode, sdName, sggs: [{ sggCode, sggName }, ...] }, ...]
 *
 * Map을 쓰는 이유: 넣은 순서가 유지됨 → 서버가 정렬해 준 순서 그대로 그려짐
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

/** 템플릿을 복제해 시도 항목(li) 하나를 만듦 */
function createRegionItem(region) {
  const template = document.getElementById("tpl-region-item");
  // content: 템플릿 안의 내용 / cloneNode(true): 안쪽 요소까지 통째로 복제
  const li = template.content.firstElementChild.cloneNode(true);
  li.dataset.sdCode = region.sdCode;           // → <li data-sd-code="11">

  const nameBtn = li.querySelector(".region-item__name");
  // textContent: 글자로만 넣음 (innerHTML과 달리 태그가 실행되지 않아 안전)
  nameBtn.textContent = region.sdName;
  nameBtn.dataset.sdCode = region.sdCode;

  const toggle = li.querySelector(".region-item__toggle");
  toggle.setAttribute("aria-label", `${region.sdName} 시군구 펼치기`);
  return li;
}

/** 상태 문구 표시 (text가 없으면 숨김) */
function setStatus(statusEl, text) {
  statusEl.textContent = text ?? "";
  statusEl.hidden = !text;
}

/** 지역 목록을 불러와 그림. 성공하면 시도별로 묶은 목록을 반환 (다음 단계 시군구에서 사용) */
async function loadRegions(listEl, statusEl) {
  setStatus(statusEl, "지역 목록을 불러오는 중…");
  try {
    const data = await apiGet(REGIONS_PATH);
    const regions = groupRegions(data.items);
    // replaceChildren: 기존 내용을 지우고 새 항목들로 한 번에 교체
    listEl.replaceChildren(...regions.map(createRegionItem));
    setStatus(statusEl, regions.length ? null : "등록된 지역이 없습니다.");
    return regions;
  } catch (error) {
    setStatus(statusEl, `지역 목록을 불러오지 못했습니다. (${error.message})`);
    return [];
  }
}

/**
 * 펼치기 버튼 클릭 처리
 * 이벤트 위임: 버튼마다 붙이지 않고 부모(#region-list) 하나에만 붙임
 *   → 목록을 JS로 새로 그려도 이벤트를 다시 붙일 필요가 없음
 */
function bindToggle(listEl) {
  listEl.addEventListener("click", (event) => {
    const toggle = event.target.closest(".region-item__toggle");
    if (!toggle) return;

    const expanded = toggle.getAttribute("aria-expanded") === "true";
    toggle.setAttribute("aria-expanded", String(!expanded));

    const name = toggle.closest(".region-item").querySelector(".region-item__name").textContent;
    toggle.setAttribute("aria-label", `${name} 시군구 ${expanded ? "펼치기" : "접기"}`);

    // 다음 단계: 여기서 시군구 목록을 펼치고 접음
  });
}

/** 사이드바 초기화: 이벤트 연결 → 목록 불러오기 */
export async function initSidebar({ regionList, regionStatus }) {
  bindToggle(regionList);
  return loadRegions(regionList, regionStatus);
}