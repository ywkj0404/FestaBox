// =============================================================================
// js/app.js
// 역할: 진입점. 이벤트 연결, 상태 관리, 전체 흐름 제어
//       데이터는 api.js로 받고, 화면은 ui.js로 그림 (이 파일은 둘을 순서대로 연결)
//
// 상태와 주소의 관계
//   클릭      → 상태 변경 → 화면 반영 → 주소 기록 → 첫 페이지 불러오기
//   시작/뒤로 → 주소 읽기 → 상태 설정 → 화면 반영 → 첫 페이지 불러오기   (applyUrlState)
//
// 목록 불러오기
//   loadFirstPage : 조건(지역·정렬·숨기기)이 바뀔 때. 목록을 비우고 1페이지부터
//   loadNextPage  : 목록 끝이 화면에 가까워질 때 (무한 스크롤). 다음 페이지를 이어 붙임
// =============================================================================

import { fetchEvents, fetchRegions } from "./api.js";
import { DEFAULT_HIDE_ENDED, DEFAULT_SORT, EVENT_PAGE_SIZE, INFINITE_SCROLL_MARGIN } from "./config.js";
import {
  appendEvents,
  els,
  markSelectedRegion,
  renderEvents,
  renderEventsError,
  renderHideEndedToggle,
  renderListHeader,
  renderRegions,
  renderSortButtons,
  setExpanded,
  setListLoading,
  setLoadMore,
  setMessage,
} from "./ui.js";
import {
  buildUrl,
  groupRegions,
  isSameSort,
  nextSort,
  readStateFromUrl,
  resolveRegion,
  sortToParam,
} from "./util.js";

// =============================================================================
// 상태
// =============================================================================
const state = {
  regionsBySd: new Map(),                         // 시도코드 → 시도 정보
  region: resolveRegion(new Map(), null, null),   // 현재 선택 지역 (처음엔 전체)
  sort: { ...DEFAULT_SORT },                      // 현재 정렬
  hideEnded: DEFAULT_HIDE_ENDED,                  // 종료 숨기기

  // 요청 번호: 조건이 바뀔 때마다 1씩 증가
  // 응답이 왔을 때 번호가 다르면 "이전 조건의 응답"이므로 버림
  latestRequest: 0,

  // [추가] 무한 스크롤
  page: 0,                  // 지금까지 불러온 마지막 페이지
  loadedIds: new Set(),     // 화면에 그린 행사 id (페이지 사이 중복 방지)
  hasMore: false,           // 더 불러올 페이지가 있는지
  loadingMore: false,       // 다음 페이지를 불러오는 중인지 (중복 요청 방지)
  moreError: false,         // 다음 페이지 실패 (자동 재시도를 멈추고 버튼으로만 재시도)
};

/** [추가] 현재 조건으로 행사 요청 (첫 페이지·다음 페이지 공통) */
function requestEvents(page) {
  return fetchEvents({
    sdCode: state.region.sdCode,
    sggCode: state.region.sggCode,
    sort: state.sort,
    hideEnded: state.hideEnded,
    page,
    size: EVENT_PAGE_SIZE,
  });
}

/** [추가] 받은 행사 중 아직 화면에 없는 것만 골라 id를 기록 */
function takeNewItems(items) {
  const fresh = items.filter((ev) => !state.loadedIds.has(ev.event_id));
  fresh.forEach((ev) => state.loadedIds.add(ev.event_id));
  return fresh;
}

/** [추가] 다 불러왔는지 판단 (불러온 개수가 전체 건수에 도달했거나, 빈 페이지가 왔으면 끝) */
function updateHasMore(data) {
  state.hasMore = data.items.length > 0 && state.page * EVENT_PAGE_SIZE < data.total_count;
}

// =============================================================================
// 주소
// =============================================================================

/**
 * 현재 상태를 주소에 기록
 *   push   : 뒤로가기 기록을 남김 (지역 이동)
 *   replace: 기록 없이 주소만 바꿈 (정렬·숨기기)
 */
function writeUrl(mode) {
  const url = buildUrl({
    sd: state.region.sdCode,
    sgg: state.region.sggCode,
    sort: sortToParam(state.sort),
    hideEnded: state.hideEnded ? null : "0",
    event: null,
  });
  if (mode === "push") history.pushState(null, "", url);
  else history.replaceState(null, "", url);
}

/** 주소의 값으로 상태를 맞추고 화면 전체를 반영 (시작, 뒤로가기) */
function applyUrlState() {
  const fromUrl = readStateFromUrl();
  state.region = resolveRegion(state.regionsBySd, fromUrl.sdCode, fromUrl.sggCode);
  state.sort = fromUrl.sort;
  state.hideEnded = fromUrl.hideEnded;

  markSelectedRegion(state.region);
  renderSortButtons(state.sort);
  renderHideEndedToggle(state.hideEnded);
  loadFirstPage();
}

// =============================================================================
// 흐름
// =============================================================================

/** 지역 목록 불러오기 → 사이드바 그리기 */
async function loadRegions() {
  setMessage(els.regionStatus, "지역 목록을 불러오는 중…");
  try {
    const data = await fetchRegions();
    const regions = groupRegions(data.items);
    state.regionsBySd = new Map(regions.map((r) => [r.sdCode, r]));
    renderRegions(regions);
    setMessage(els.regionStatus, regions.length ? null : "등록된 지역이 없습니다.");
  } catch (error) {
    setMessage(els.regionStatus, `지역 목록을 불러오지 못했습니다. (${error.message})`);
  }
}

/** [변경] 조건이 바뀌었을 때: 무한 스크롤 상태를 초기화하고 1페이지부터 */
async function loadFirstPage() {
  const requestId = ++state.latestRequest;

  state.page = 0;
  state.loadedIds = new Set();
  state.hasMore = false;
  state.loadingMore = false;
  state.moreError = false;

  renderListHeader(state.region.label);
  setListLoading(true);
  setLoadMore("idle");

  try {
    const data = await requestEvents(1);
    if (requestId !== state.latestRequest) return;   // 그 사이 조건이 바뀌었으면 버림

    state.page = 1;
    updateHasMore(data);

    renderListHeader(state.region.label, data.total_count);
    renderEvents(takeNewItems(data.items), { hideEnded: state.hideEnded });
    window.scrollTo({ top: 0 });                     // 조건이 바뀌면 목록 맨 위부터

    recheckSentinel();   // 첫 페이지가 화면을 다 못 채웠으면 바로 다음 페이지로
  } catch (error) {
    if (requestId !== state.latestRequest) return;
    renderEventsError(error.message);
  } finally {
    if (requestId === state.latestRequest) setListLoading(false);
  }
}

/** [추가] 목록 끝에 다다랐을 때: 다음 페이지를 불러와 이어 붙임 */
async function loadNextPage() {
  // 더 없음 / 이미 불러오는 중 / 실패 후 버튼 대기 중이면 요청하지 않음
  if (!state.hasMore || state.loadingMore || state.moreError) return;

  // 이 요청을 시작한 시점의 조건 번호 (응답이 왔을 때 조건이 바뀌었는지 확인용)
  const requestId = state.latestRequest;
  const nextPage = state.page + 1;

  state.loadingMore = true;
  setLoadMore("loading");

  try {
    const data = await requestEvents(nextPage);
    if (requestId !== state.latestRequest) return;   // 조건이 바뀌었으면 버림

    state.page = nextPage;
    updateHasMore(data);
    appendEvents(takeNewItems(data.items));

    // 끝까지 왔으면 "모든 행사를 불러왔습니다", 아니면 표시 없음
    setLoadMore(state.hasMore ? "idle" : "end");
  } catch {
    if (requestId !== state.latestRequest) return;
    state.moreError = true;
    setLoadMore("error");
  } finally {
    if (requestId === state.latestRequest) {
      state.loadingMore = false;
      // 이어 붙인 뒤에도 목록 끝이 아직 화면 안이면 계속 불러옴 (아주 큰 화면 등)
      if (!state.moreError) recheckSentinel();
    }
  }
}

/** [추가] "다시 시도" 버튼 */
function retryNextPage() {
  state.moreError = false;
  loadNextPage();
}

/** 지역 선택 (사이드바 클릭) */
function selectRegion(sdCode, sggCode) {
  const region = resolveRegion(state.regionsBySd, sdCode, sggCode);
  if (region.sdCode === state.region.sdCode && region.sggCode === state.region.sggCode) return;

  state.region = region;
  markSelectedRegion(region);
  writeUrl("push");
  loadFirstPage();
}

/** 정렬 버튼 클릭 */
function changeSort(key) {
  const sort = nextSort(state.sort, key);
  if (isSameSort(sort, state.sort)) return;

  state.sort = sort;
  renderSortButtons(sort);
  writeUrl("replace");
  loadFirstPage();
}

/** 종료 숨기기 토글 클릭 */
function toggleHideEnded() {
  state.hideEnded = !state.hideEnded;
  renderHideEndedToggle(state.hideEnded);
  writeUrl("replace");
  loadFirstPage();
}

/** 행사 상세 열기 (상세 화면 단계에서 구현) */
function openEvent(eventId) {
  console.log("상세 열기:", eventId);
}

// =============================================================================
// [추가] 무한 스크롤 감지
// =============================================================================
let sentinelObserver = null;

/**
 * 감지용 요소(#list-sentinel)가 화면 아래 INFINITE_SCROLL_MARGIN 안에 들어오면 다음 페이지 요청
 * rootMargin 아래쪽 값: 화면보다 그만큼 아래까지 미리 감지 → 사용자가 끝에 닿기 전에 불러옴
 */
function bindInfiniteScroll() {
  sentinelObserver = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) loadNextPage();
    },
    { rootMargin: `0px 0px ${INFINITE_SCROLL_MARGIN} 0px` },
  );
  sentinelObserver.observe(els.listSentinel);
}

/**
 * 감지 다시 확인
 * IntersectionObserver는 "보임 ↔ 안 보임"이 바뀔 때만 알려 줌
 * → 카드를 붙인 뒤에도 감지 요소가 계속 보이는 상태면 알림이 다시 오지 않음
 * → 관찰을 껐다 켜면 현재 상태를 한 번 새로 알려 주므로, 필요하면 다음 페이지가 이어서 요청됨
 */
function recheckSentinel() {
  if (!sentinelObserver) return;
  sentinelObserver.unobserve(els.listSentinel);
  sentinelObserver.observe(els.listSentinel);
}

// =============================================================================
// 이벤트 연결
// =============================================================================

/** 사이드바 클릭 (이벤트 위임) */
function bindSidebarEvents() {
  els.regionList.addEventListener("click", (event) => {
    const toggle = event.target.closest(".region-item__toggle");
    if (toggle) {
      setExpanded(toggle, toggle.getAttribute("aria-expanded") !== "true");
      return;
    }

    const sdBtn = event.target.closest(".region-item__name");
    if (sdBtn) {
      selectRegion(sdBtn.dataset.sdCode, null);
      return;
    }

    const sggBtn = event.target.closest(".sgg-item__name");
    if (sggBtn) {
      selectRegion(sggBtn.dataset.sdCode, sggBtn.dataset.sggCode);
    }
  });
}

/** 목록 헤더(정렬·숨기기), 카드, 다시 시도 버튼 */
function bindListEvents() {
  els.sortGroup.addEventListener("click", (event) => {
    const btn = event.target.closest(".sort-btn");
    if (btn) changeSort(btn.dataset.sort);
  });

  els.hideEndedToggle.addEventListener("click", toggleHideEnded);

  els.eventGrid.addEventListener("click", (event) => {
    const link = event.target.closest(".card__link");
    if (!link) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;

    event.preventDefault();
    openEvent(link.dataset.eventId);
  });

  els.listMoreRetry.addEventListener("click", retryNextPage);   // [추가]
}

/** 뒤로가기/앞으로가기: 주소의 상태로 복원 */
function bindHistoryEvents() {
  window.addEventListener("popstate", applyUrlState);
}

// =============================================================================
// 시작
// =============================================================================
async function init() {
  bindSidebarEvents();
  bindListEvents();
  bindHistoryEvents();
  bindInfiniteScroll();   // [추가]

  await loadRegions();
  applyUrlState();
}

init();