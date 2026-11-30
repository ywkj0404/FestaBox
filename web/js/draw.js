// =====================================================================================
// web/js/draw.js
// api에서 받아온 데이터를 html에 그림
//
// js/app.js에서 사용
// =====================================================================================

import {
  STATUS_LABEL,
  format_period,
  html_to_text,
  extract_url,
} from "./util.js";

/**
 * (groups: 시도별로 묶은 지역 목록, util.js group_regions 결과) -> void
 * 시도/시군구 template을 복제해 #region-list에 그림
 */
export function draw_regions(groups) {
  const region_list = document.getElementById("region-list");
  const sd_tpl = document.getElementById("sd-item-tpl");
  const sgg_tpl = document.getElementById("sgg-item-tpl");
  const frag = document.createDocumentFragment();   // 모아서 한 번에 붙임

  for (const g of groups) {
    // 시도 항목
    const sd = sd_tpl.content.firstElementChild.cloneNode(true);
    sd.dataset.sdCode = g.sd_code;
    sd.querySelector(".sd-item__name").textContent = g.sd_name;

    // 시도 안의 시군구 목록
    const sgg_list = sd.querySelector(".sgg-list");
    for (const s of g.sggs) {
      const sgg = sgg_tpl.content.firstElementChild.cloneNode(true);
      sgg.dataset.sdCode = g.sd_code;
      sgg.dataset.sggCode = s.sgg_code;
      sgg.querySelector(".sgg-item__name").textContent = s.sgg_name;
      sgg_list.appendChild(sgg);
    }

    frag.appendChild(sd);
  }

  region_list.replaceChildren(frag);   // 기존 내용 지우고 교체
}

/**
 * (count: number) -> void
 * 메인 헤더의 이벤트 건수(#event-count) 표시
 */
export function draw_event_count(count) {
  document.getElementById("event-count").textContent = count.toLocaleString();
}

/**
 * (event: EventRes) -> HTMLElement
 * 이벤트 카드 template을 복제해 카드 하나를 만듦
 */
function create_event_card(event) {
  const tpl = document.getElementById("event-card-tpl");
  const card = tpl.content.firstElementChild.cloneNode(true);
  card.dataset.eventId = event.event_id;   // 상세 화면 이동에 사용

  // 이미지: 썸네일(포스터 → 첫 번째 이미지)이 없거나 불러오기 실패면 "이미지 없음"
  const img = card.querySelector(".event-card__img");
  const no_img = card.querySelector(".event-card__no-img");
  const show_no_img = () => {
    img.hidden = true;
    no_img.hidden = false;
  };
  if (event.thumbnail_url) {
    img.src = event.thumbnail_url;
    img.alt = event.title;
    img.addEventListener("error", show_no_img, { once: true });
  } else {
    show_no_img();
  }

  // 상태 배지
  const status = card.querySelector(".event-card__status");
  status.textContent = STATUS_LABEL[event.status] ?? event.status;
  status.classList.add(`badge--${event.status.toLowerCase()}`);

  // 제목, 기간, 지역
  card.querySelector(".event-card__title").textContent = event.title;
  card.querySelector(".event-card__period").textContent =
    format_period(event.start_date, event.end_date);
  card.querySelector(".event-card__region").textContent =
    `${event.region.sd_name} ${event.region.sgg_name}`;

  return card;
}

/**
 * (events: EventRes[], append: bool = false) -> void
 * 이벤트 카드 목록(#event-list) 그리기
 * append가 false면 기존 카드를 지우고 새로 그림, true면 뒤에 이어 붙임 (무한 스크롤)
 */
export function draw_events(events, append = false) {
  const event_list = document.getElementById("event-list");
  const frag = document.createDocumentFragment();   // 모아서 한 번에 붙임

  for (const event of events) {
    frag.appendChild(create_event_card(event));
  }

  if (append) {
    event_list.appendChild(frag);
  } else {
    event_list.replaceChildren(frag);
  }
}

/**
 * (text: str) -> void
 * 목록 아래 안내 문구(#list-status) 표시, 빈 문자열이면 지움
 */
export function draw_list_status(text) {
  document.getElementById("list-status").textContent = text;
}

/**
 * (el: HTMLElement, status: EventStatus) -> void
 * 상태 배지 문구와 색 클래스 지정
 */
function set_status_badge(el, status) {
  el.textContent = STATUS_LABEL[status] ?? status;
  el.className = `badge badge--${status.toLowerCase()}`;
}

/**
 * (detail: EventDetailRes) -> void
 * 상세 화면 정보 영역 그리기 (값이 없는 항목은 그리지 않음)
 */
export function draw_event_detail(detail) {
  const { event } = detail;
  const info = detail.info ?? {};   // 상세 정보가 아직 없으면 빈 객체로

  // 상태, 제목, 기간
  set_status_badge(document.getElementById("detail-status"), event.status);
  document.getElementById("detail-title").textContent = event.title;
  document.getElementById("detail-period").textContent =
    format_period(event.start_date, event.end_date);

  // 한 줄 정보: [이름, 값]
  const address = [event.addr1, event.addr2].filter(Boolean).join(" ");
  const rows = [
    ["장소", info.eventplace],
    ["주소", address],
    ["이용 요금", info.usetimefestival],
    ["관람 연령", info.agelimit],
    ["공연 시간", info.playtime],
    ["예매처", info.bookingplace],
  ];
  const row_tpl = document.getElementById("detail-row-tpl");
  const row_frag = document.createDocumentFragment();
  for (const [label, value] of rows) {
    const text = html_to_text(value);
    if (!text) continue;
    const row = row_tpl.content.firstElementChild.cloneNode(true);
    row.querySelector(".detail-row__label").textContent = label;
    row.querySelector(".detail-row__value").textContent = text;
    row_frag.appendChild(row);
  }
  document.getElementById("detail-rows").replaceChildren(row_frag);

  // 홈페이지·예매 버튼: 값 안에 링크 주소가 있을 때만
  const links = [
    ["홈페이지", extract_url(info.eventhomepage)],
    ["예매하기", extract_url(info.bookingplace)],
  ];
  const link_frag = document.createDocumentFragment();
  for (const [label, url] of links) {
    if (!url) continue;
    const a = document.createElement("a");
    a.className = "detail__link";
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.textContent = label;
    link_frag.appendChild(a);
  }
  document.getElementById("detail-links").replaceChildren(link_frag);

  // 긴 글: [제목, 값]
  const sponsor = [
    [info.sponsor1, info.sponsor1tel],
    [info.sponsor2, info.sponsor2tel],
  ]
    .map(([name, tel]) => [html_to_text(name), html_to_text(tel)])
    .filter(([name]) => name)
    .map(([name, tel]) => (tel ? `${name} (${tel})` : name))
    .join("\n");
  const sections = [
    ["프로그램", html_to_text(info.program)],
    ["장소 안내", html_to_text(info.placeinfo)],
    ["할인 정보", html_to_text(info.discountinfofestival)],
    ["주최·주관", sponsor],
  ];
  const sec_tpl = document.getElementById("detail-section-tpl");
  const sec_frag = document.createDocumentFragment();
  for (const [title, text] of sections) {
    if (!text) continue;
    const sec = sec_tpl.content.firstElementChild.cloneNode(true);
    sec.querySelector(".detail-section__title").textContent = title;
    sec.querySelector(".detail-section__text").textContent = text;
    sec_frag.appendChild(sec);
  }
  document.getElementById("detail-sections").replaceChildren(sec_frag);
}

/**
 * (images: EventImageRes[], index: number) -> void
 * 이미지 뷰어 그리기: index번째 이미지, 이전/다음 버튼, "3 / 7" 번호
 */
export function draw_viewer(images, index) {
  const img = document.getElementById("viewer-img");
  const no_img = document.getElementById("viewer-no-img");
  const prev = document.getElementById("viewer-prev");
  const next = document.getElementById("viewer-next");
  const count = document.getElementById("viewer-count");

  // 이미지가 없거나 불러오기 실패면 "이미지 없음"
  const show_no_img = () => {
    img.hidden = true;
    no_img.hidden = false;
  };

  if (images.length === 0) {
    show_no_img();
    img.removeAttribute("src");
    prev.hidden = true;
    next.hidden = true;
    count.textContent = "";
    return;
  }

  img.hidden = false;
  no_img.hidden = true;
  img.onerror = show_no_img;   // 이미지를 바꿀 때마다 덮어쓰도록 속성으로 지정
  img.src = images[index].image_url;

  // 처음/끝에서도 순환하므로 항상 표시, 이미지가 1장뿐이면 넘길 게 없어 숨김
  prev.hidden = images.length < 2;
  next.hidden = images.length < 2;
  count.textContent = `${index + 1} / ${images.length}`;
}
