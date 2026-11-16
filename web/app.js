// =============================================================================
// js/app.js
// 역할: 페이지 진입점. 화면 요소를 찾아 두고 각 영역의 초기화를 호출
//       (type="module"로 불러오므로 HTML을 다 읽은 뒤 실행됨 → DOMContentLoaded 불필요)
// =============================================================================

import {initSidebar} from "./sidebar.js"

// 자주 쓰는 영역들 변수로 사용
const els = {
  sidebar: document.getElementById("sidebar"),
  regionList: document.getElementById("region-list"),
  regionStatus: document.getElementById("region-status"),
  main: document.getElementById("main"),
};

function initRegionToggle(listEl) {
  listEl.addEventListener("click", (event) => {
    const toggle = event.target.closest(".region-item__toggle");
    if (!toggle) return;

    const expanded = toggle.getAttribute("aria-expanded") === "true";
    toggle.setAttribute("aria-expanded", String(!expanded));

    const name = toggle.closest(".region-item").querySelector(".region-item__name").textContent;
    toggle.setAttribute("aria-label", `${name} 시군구 ${expanded ? "펼치기" : "접기"}`);
  })
}

async function init() {
  // initSidebar(els.sidebar);   ← 지역 목록 그리기
  // initMain(els.main);         ← 행사 목록 / 상세 화면
  console.log("festa-box 시작", els);
  const regions = await initSidebar(els);
  console.log(`시도 ${regions.length}개 불러옴`, regions);
  initRegionToggle(els.regionList);
}

init();