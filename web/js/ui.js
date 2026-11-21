// =============================================================================
// js/ui.js
// 역할: DOM 요소 선택과 화면 그리기
//       - 받은 데이터를 화면에 반영하는 일만 함
//       - API 호출, 이벤트 연결, 상태 저장은 하지 않음 (app.js 담당)
// 사용처: app.js
// =============================================================================

import { SORT_LABEL, STATUS_LABEL } from "./config.js";
import { buildUrl, formatDate } from "./util.js";

// =============================================================================
// DOM 요소 (페이지에 하나뿐인 요소를 한 번만 찾아 둠)
// type="module" 스크립트는 HTML을 다 읽은 뒤 실행되므로 바로 찾아도 됨
// =============================================================================
export const els = {
  // 사이드바
  regionList: document.getElementById("region-list"),
  regionStatus: document.getElementById("region-status"),
  // 메인 - 목록
  listTitle: document.getElementById("list-title"),
  listCount: document.getElementById("list-count"),
  listState: document.getElementById("list-state"),
  eventGrid: document.getElementById("event-grid"),
  // 메인 - 목록 컨트롤
  sortGroup: document.getElementById("sort-group"),
  hideEndedToggle: document.getElementById("hide-ended-toggle"),
  // 메인 - 무한 스크롤
  listMore: document.getElementById("list-more"),
  listMoreText: document.getElementById("list-more-text"),
  listMoreRetry: document.getElementById("list-more-retry"),
  listSentinel: document.getElementById("list-sentinel"),
};

// =============================================================================
// 공통
// =============================================================================

/** 템플릿의 첫 번째 요소를 복제 */
function cloneTemplate(id) {
  return document.getElementById(id).content.firstElementChild.cloneNode(true);
}

/** 안내 문구 표시 (text가 없으면 숨김) */
export function setMessage(el, text) {
  el.textContent = text ?? "";
  el.hidden = !text;
}

// =============================================================================
// 사이드바
// =============================================================================

function createSggItem(sdCode, sgg) {
  const li = cloneTemplate("tpl-sgg-item");
  const nameBtn = li.querySelector(".sgg-item__name");
  nameBtn.textContent = sgg.sggName;
  nameBtn.dataset.sdCode = sdCode;
  nameBtn.dataset.sggCode = sgg.sggCode;
  return li;
}

function createRegionItem(region) {
  const li = cloneTemplate("tpl-region-item");
  li.dataset.sdCode = region.sdCode;

  const nameBtn = li.querySelector(".region-item__name");
  // textContent: 글자로만 넣음 (innerHTML과 달리 태그가 실행되지 않아 안전)
  nameBtn.textContent = region.sdName;
  nameBtn.dataset.sdCode = region.sdCode;

  const toggle = li.querySelector(".region-item__toggle");
  const sggList = li.querySelector(".sgg-list");
  // 버튼과 목록을 id로 연결 → 화면 낭독기가 이 버튼이 어떤 목록을 펼치는지 알 수 있음
  sggList.id = `sgg-list-${region.sdCode}`;
  toggle.setAttribute("aria-controls", sggList.id);
  toggle.setAttribute("aria-label", `${region.sdName} 시군구 펼치기`);

  sggList.replaceChildren(...region.sggs.map((sgg) => createSggItem(region.sdCode, sgg)));
  // 시군구가 없는 시도는 펼칠 것이 없으므로 버튼 숨김
  toggle.hidden = region.sggs.length === 0;
  return li;
}

/** 시도 목록 전체를 그림 (기존 내용은 지우고 교체) */
export function renderRegions(regions) {
  els.regionList.replaceChildren(...regions.map(createRegionItem));
}

/** 시군구 목록 펼치기/접기 (버튼 상태, 목록 표시, 설명 문구를 함께 바꿈) */
export function setExpanded(toggle, expand) {
  const item = toggle.closest(".region-item");
  const name = item.querySelector(".region-item__name").textContent;

  toggle.setAttribute("aria-expanded", String(expand));   // CSS가 이 값을 보고 아이콘 회전
  toggle.setAttribute("aria-label", `${name} 시군구 ${expand ? "접기" : "펼치기"}`);
  item.querySelector(".sgg-list").hidden = !expand;
}

/** 선택 표시 변경 (이전 선택 지우기 → 새 선택 표시) */
export function markSelectedRegion(region) {
  const list = els.regionList;
  list.querySelectorAll(".is-selected").forEach((el) => el.classList.remove("is-selected"));
  list.querySelectorAll("[aria-current]").forEach((el) => el.removeAttribute("aria-current"));
  if (!region.sdCode) return;

  // CSS.escape: 코드값을 선택자 문자열에 안전하게 넣기 위함
  const item = list.querySelector(`.region-item[data-sd-code="${CSS.escape(region.sdCode)}"]`);
  if (!item) return;

  let selectedBtn;
  if (region.sggCode) {
    selectedBtn = item.querySelector(`.sgg-item__name[data-sgg-code="${CSS.escape(region.sggCode)}"]`);
    selectedBtn.closest(".sgg-item").classList.add("is-selected");
    // 시군구가 선택됐으면 부모 시도를 펼쳐서 보이게 (주소로 바로 들어온 경우)
    setExpanded(item.querySelector(".region-item__toggle"), true);
  } else {
    selectedBtn = item.querySelector(".region-item__name");
    item.classList.add("is-selected");
  }

  // aria-current: 화면 낭독기에 "현재 선택된 항목"임을 알림
  selectedBtn.setAttribute("aria-current", "true");
  // 사이드바 스크롤 밖에 있으면 보이는 위치로 (이미 보이면 움직이지 않음)
  selectedBtn.scrollIntoView({ block: "nearest" });
}

// =============================================================================
// 메인 - 행사 목록
// =============================================================================

/** 이미지 틀을 "이미지 없음" 상태로 (썸네일이 없거나 주소가 깨진 경우) */
function showEmptyThumb(thumbEl) {
  thumbEl.className = "card__thumb card__thumb--empty";
  thumbEl.textContent = "이미지 없음";   // img도 함께 지워짐
}

/** 행사 하나 → 카드(article) 하나 */
function createCard(ev) {
  const card = cloneTemplate("tpl-card");

  // 링크: 현재 조건(지역 등)은 유지하고 event만 추가
  // → 새 탭으로 열거나 주소를 복사해도 같은 상세 화면이 열림
  const link = card.querySelector(".card__link");
  link.href = buildUrl({ event: ev.event_id }).search;
  link.dataset.eventId = ev.event_id;

  // 이미지
  const thumb = card.querySelector(".card__thumb");
  const img = thumb.querySelector("img");
  if (ev.thumbnail_url) {
    img.src = ev.thumbnail_url;
    img.alt = `${ev.title} 포스터`;
    // 포스터가 아닌 사진이면 가운데 기준 (서버가 값을 주지 않으면 포스터로 간주)
    if (ev.thumbnail_is_poster === false) thumb.classList.add("card__thumb--photo");
    img.addEventListener("error", () => showEmptyThumb(thumb), { once: true });
  } else {
    showEmptyThumb(thumb);
  }

  // 상태 배지
  const badge = card.querySelector(".status-badge");
  badge.textContent = STATUS_LABEL[ev.status] ?? "";
  badge.classList.add(`status-badge--${ev.status.toLowerCase()}`);

  // 제목 / 날짜 / 지역
  card.querySelector(".card__title").textContent = ev.title;

  const start = card.querySelector(".card__start");
  start.dateTime = ev.start_date;
  start.textContent = formatDate(ev.start_date);

  const end = card.querySelector(".card__end");
  end.dateTime = ev.end_date;
  end.textContent = formatDate(ev.end_date);

  card.querySelector(".card__place").textContent =
    [ev.region?.sd_name, ev.region?.sgg_name].filter(Boolean).join(" ");

  return card;
}

/** 목록 헤더: 지역 이름과 건수 (건수를 모르면 비움) */
export function renderListHeader(label, totalCount = null) {
  els.listTitle.textContent = label;
  els.listCount.textContent = totalCount === null ? "" : `총 ${totalCount.toLocaleString()}건`;
}

/** 불러오는 중 표시
 *  처음에는 안내 문구, 이미 카드가 있으면 흐리게만 (화면이 깜빡이지 않게) */
export function setListLoading(isLoading) {
  els.eventGrid.setAttribute("aria-busy", String(isLoading));
  if (isLoading && !els.eventGrid.childElementCount) {
    setMessage(els.listState, "행사를 불러오는 중…");
  }
}

/** 행사 카드 목록을 그림 (기존 카드는 지우고 교체) */
export function renderEvents(items, { hideEnded = false } = {}) {
  els.eventGrid.replaceChildren(...items.map(createCard));
  const emptyText = hideEnded
    ? "진행 중이거나 예정된 행사가 없습니다."
    : "이 지역에 등록된 행사가 없습니다.";
  setMessage(els.listState, items.length ? null : emptyText);
}

/** 목록을 비우고 에러 문구 표시 */
export function renderEventsError(message) {
  els.eventGrid.replaceChildren();
  setMessage(els.listState, `행사를 불러오지 못했습니다. (${message})`);
}

/** 정렬 버튼 상태 표시 (선택 표시, 화살표 방향, 화면 낭독기용 설명) */
export function renderSortButtons(sort) {
  els.sortGroup.querySelectorAll(".sort-btn").forEach((btn) => {
    const key = btn.dataset.sort;
    const active = key === sort.key;

    btn.classList.toggle("is-active", active);
    btn.classList.toggle("is-asc", active && sort.order === "asc");
    btn.setAttribute("aria-pressed", String(active));

    // 예: "날짜순, 현재 오름차순" / 방향이 없는 기본순은 이름만
    btn.setAttribute(
      "aria-label",
      active && sort.order ? `${SORT_LABEL[key]}, 현재 ${sort.order === "asc" ? "오름차순" : "내림차순"}` : SORT_LABEL[key],
    );
  });
}

/** 종료 숨기기 토글 상태 표시 */
export function renderHideEndedToggle(on) {
  els.hideEndedToggle.setAttribute("aria-checked", String(on));
}

/** 다음 페이지 카드를 기존 카드 뒤에 이어 붙임 */
export function appendEvents(items) {
  els.eventGrid.append(...items.map(createCard));
}

/**
 * 다음 페이지 상태 표시
 * @param {"idle"|"loading"|"error"|"end"} status
 *   idle    : 아무것도 표시하지 않음
 *   loading : "더 불러오는 중…"
 *   error   : 실패 문구 + 다시 시도 버튼
 *   end     : "모든 행사를 불러왔습니다."
 */
const LOAD_MORE_TEXT = {
  loading: "더 불러오는 중…",
  error: "다음 행사를 불러오지 못했습니다.",
  end: "모든 행사를 불러왔습니다.",
};

export function setLoadMore(status) {
  els.listMore.hidden = status === "idle";
  els.listMoreText.textContent = LOAD_MORE_TEXT[status] ?? "";
  els.listMoreRetry.hidden = status !== "error";
}