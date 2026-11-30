// =====================================================================================
// web/js/app.js
// 진입 파일: api 요청, 그리기, 이벤트 연결
//
// index.html에서 사용
// =====================================================================================

import {
  get_regions,
  get_events,
  get_events_by_region,
  get_event_info,
} from "./api.js";
import {
  draw_regions,
  draw_event_count,
  draw_events,
  draw_list_status,
  draw_event_detail,
  draw_viewer,
} from "./draw.js";
import { group_regions } from "./util.js";

// 현재 선택한 지역 (둘 다 null이면 전체 지역)
const region = {
  sd_code: null,    // 시도 코드
  sgg_code: null,   // 시군구 코드 (시도 전체면 null)
};

// 무한 스크롤 상태
const list = {
  page: 1,          // 다음에 요청할 페이지
  has_more: true,   // 더 불러올 페이지가 있는지
  loading: false,   // 요청 중이면 중복 요청 막기
};

// 목록 끝(#list-status)이 보이는지 감시 (main()에서 생성)
let observer = null;

// 상세 화면 이미지 뷰어 상태
const viewer = {
  images: [],   // EventImageRes[] (포스터 먼저)
  index: 0,     // 지금 보여주는 이미지 번호
};

// 상세 화면으로 가기 전 목록 스크롤 위치 (돌아올 때 복원)
let list_scroll_top = 0;

/**
 * () -> { from_year, to_year, sort, hide_ended }
 * 메인 헤더에서 현재 선택한 조회 조건 읽기
 */
function read_header_options() {
  return {
    from_year: document.getElementById("from-year").value,
    to_year: document.getElementById("to-year").value,
    sort: document.getElementById("sort").value || undefined,   // 기본순은 보내지 않음
    hide_ended: document.getElementById("hide-ended").checked,
  };
}

/**
 * (reset: bool = true) -> Promise<void>
 * 선택한 지역 + 헤더 조건으로 이벤트 기본 정보 목록(EventListRes) 불러오기
 * reset이 true면 1페이지부터 새로 그림 (조건 변경), false면 다음 페이지를 이어 붙임
 */
async function load_events(reset = true) {
  // 다음 페이지 요청인데 이미 요청 중이거나 더 없으면 무시
  if (!reset && (list.loading || !list.has_more)) return;

  if (reset) {
    close_detail();   // 상세 화면에서 지역을 눌러도 목록으로
    list.page = 1;
    list.has_more = true;
    document.querySelector(".main").scrollTop = 0;   // 새 조건은 맨 위부터
  }

  list.loading = true;
  draw_list_status("불러오는 중...");

  // 헤더 조회 조건 + 페이지
  const options = { ...read_header_options(), page: list.page };

  try {
    // 지역 선택 여부에 따라 전체 / 지역별 목록 요청
    const res = region.sd_code
      ? await get_events_by_region(region.sd_code, region.sgg_code, options)
      : await get_events(options);

    draw_event_count(res.total_count);
    draw_events(res.items, !reset);

    list.has_more = res.page * res.size < res.total_count;
    list.page = res.page + 1;
    draw_list_status(res.total_count === 0 ? "조건에 맞는 행사가 없습니다." : "");
  } catch (err) {
    console.error(err.code, err.message, err);
    draw_list_status("목록을 불러오지 못했습니다.");
  } finally {
    list.loading = false;
  }

  // 화면이 커서 목록 끝이 아직 보이면 감시를 다시 걸어 다음 페이지를 바로 요청
  if (observer && list.has_more) {
    const status = document.getElementById("list-status");
    observer.unobserve(status);
    observer.observe(status);
  }
}

/**
 * () -> void
 * 무한 스크롤: 목록 끝(#list-status)이 보이면 다음 페이지 불러오기
 */
function init_infinite_scroll() {
  observer = new IntersectionObserver(
    (entries) => {
      if (entries[0].isIntersecting) load_events(false);
    },
    {
      root: document.querySelector(".main"),   // 스크롤되는 영역
      rootMargin: "0px 0px 300px 0px",         // 끝에 닿기 조금 전에 미리 요청
    },
  );
  observer.observe(document.getElementById("list-status"));
}

/**
 * () -> void
 * 메인 헤더 초기화: 시작 연도 ≤ 종료 연도 유지, 조건이 바뀌면 목록 다시 불러오기
 * (연도 선택지는 index.html에 작성)
 */
function init_main_header() {
  const from = document.getElementById("from-year");
  const to = document.getElementById("to-year");

  // 시작 연도를 종료 연도보다 늦게 고르면 종료 연도를 같이 올림 (반대도 동일)
  from.addEventListener("change", () => {
    if (Number(from.value) > Number(to.value)) to.value = from.value;
    load_events();
  });
  to.addEventListener("change", () => {
    if (Number(to.value) < Number(from.value)) from.value = to.value;
    load_events();
  });

  document.getElementById("sort").addEventListener("change", () => load_events());
  document
    .getElementById("hide-ended")
    .addEventListener("change", () => load_events());
}

/**
 * (event_id: str) -> Promise<void>
 * 이벤트 상세 정보를 불러와 목록 대신 상세 화면 표시
 */
async function open_detail(event_id) {
  const main_el = document.querySelector(".main");

  try {
    const detail = await get_event_info(event_id);

    draw_event_detail(detail);
    viewer.images = detail.images;
    viewer.index = 0;
    draw_viewer(viewer.images, viewer.index);

    // 목록은 숨기기만 함 (돌아오면 스크롤 위치 그대로)
    list_scroll_top = main_el.scrollTop;
    document.getElementById("list-view").hidden = true;
    document.getElementById("detail-view").hidden = false;
    main_el.scrollTop = 0;
  } catch (err) {
    console.error(err.code, err.message, err);
  }
}

/**
 * () -> void
 * 상세 화면을 닫고 목록으로 돌아가기 (스크롤 위치 복원)
 */
function close_detail() {
  document.getElementById("detail-view").hidden = true;
  document.getElementById("list-view").hidden = false;
  document.querySelector(".main").scrollTop = list_scroll_top;
}

/**
 * (step: number) -> void
 * 이미지 뷰어 이전(-1)/다음(+1) 이미지로 이동
 * 처음에서 이전 → 마지막, 마지막에서 다음 → 처음으로 순환
 */
function move_viewer(step) {
  const count = viewer.images.length;   // 전체 이미지 수
  if (count === 0) return;
  viewer.index = (viewer.index + step + count) % count;
  draw_viewer(viewer.images, viewer.index);
}

/**
 * () -> void
 * 상세 화면 이벤트 연결: 카드 클릭, 목록으로, 이미지 이전/다음
 */
function init_detail() {
  // 카드 클릭 → 상세 (카드마다 리스너를 달지 않고 목록 하나에서 처리)
  document.getElementById("event-list").addEventListener("click", (e) => {
    const card = e.target.closest(".event-card");
    if (card) open_detail(card.dataset.eventId);
  });

  document.getElementById("detail-back").addEventListener("click", close_detail);
  document
    .getElementById("viewer-prev")
    .addEventListener("click", () => move_viewer(-1));
  document
    .getElementById("viewer-next")
    .addEventListener("click", () => move_viewer(1));
}

/**
 * (open: bool) -> void
 * 모바일 지역 목록 열기/닫기 (PC에서는 CSS가 항상 보여주므로 영향 없음)
 */
function set_menu_open(open) {
  const menu_btn = document.getElementById("menu-toggle");
  document.getElementById("sidebar").classList.toggle("is-menu-open", open);
  menu_btn.setAttribute("aria-expanded", String(open));
  menu_btn.setAttribute("aria-label", open ? "지역 목록 닫기" : "지역 목록 열기");
}

/**
 * () -> void
 * ☰ 버튼: 누를 때마다 지역 목록 열고 닫기
 */
function init_menu() {
  document.getElementById("menu-toggle").addEventListener("click", () => {
    const is_open = document
      .getElementById("sidebar")
      .classList.contains("is-menu-open");
    set_menu_open(!is_open);
  });
}

/**
 * (sd_item: HTMLElement) -> void
 * 시도 펼치기/접기, 한 번에 하나의 시도만 펼침
 */
function toggle_sd(sd_item) {
  const will_open = !sd_item.classList.contains("is-open");   // 이번 클릭 후 상태

  // 다른 시도는 모두 접기
  document.querySelectorAll("#region-list .sd-item.is-open").forEach((el) => {
    el.classList.remove("is-open");
    el.querySelector(".sgg-list").hidden = true;
  });

  sd_item.classList.toggle("is-open", will_open);
  sd_item.querySelector(".sgg-list").hidden = !will_open;
}

/**
 * (item: HTMLElement) -> void
 * 선택한 시도/시군구 항목 강조 (기존 선택 해제)
 */
function select_region(item) {
  document.querySelectorAll("#region-list .is-selected").forEach((el) => {
    el.classList.remove("is-selected");
  });
  item.classList.add("is-selected");
}

/**
 * (e: MouseEvent) -> void
 * #region-list 클릭 처리 (펼치기 버튼, 시도 이름, 시군구 이름)
 */
function on_region_click(e) {
  const toggle = e.target.closest(".sd-item__toggle");
  const sd_name = e.target.closest(".sd-item__name");
  const sgg_name = e.target.closest(".sgg-item__name");

  // 펼치기/접기
  if (toggle) {
    toggle_sd(toggle.closest(".sd-item"));
    return;
  }

  // 시도 전체 이벤트
  if (sd_name) {
    select_region(sd_name);
    region.sd_code = sd_name.closest(".sd-item").dataset.sdCode;
    region.sgg_code = null;
    set_menu_open(false);   // 모바일: 지역을 고르면 목록 자동으로 닫기
    load_events();
    return;
  }

  // 시군구 이벤트
  if (sgg_name) {
    const { sdCode, sggCode } = sgg_name.closest(".sgg-item").dataset;
    select_region(sgg_name);
    region.sd_code = sdCode;
    region.sgg_code = sggCode;
    set_menu_open(false);   // 모바일: 지역을 고르면 목록 자동으로 닫기
    load_events();
  }
}

/**
 * () -> Promise<void>
 * 이벤트 연결, 첫 이벤트 목록 불러오기, 지역 목록 그리기
 */
async function main() {
  init_main_header();
  init_detail();
  init_menu();

  document
    .getElementById("region-list")
    .addEventListener("click", on_region_click);

  // 전체 지역 이벤트 목록 (지역 목록을 기다리지 않고 바로 요청)
  init_infinite_scroll();
  load_events();

  // regions api 요청 및 그리기
  try {
    const regions = await get_regions();
    draw_regions(group_regions(regions.items));
  } catch (err) {
    console.error(err);
  }
}

main();
