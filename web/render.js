// =====================================================================================
// web/render.js
// 받아온 데이터를 HTML로 그리는 함수 모음 (데이터 요청은 api.js에서 담당)
// - 모든 텍스트는 textContent로 넣어서 이벤트 내용에 섞인 HTML이 실행되지 않게 함
// - 클릭 같은 동작은 콜백으로 받아서 연결 (무엇을 할지는 페이지 스크립트가 결정)
//
// index.js 등 페이지 스크립트에서 사용
// =====================================================================================

// 진행 상태 표시 이름
const STATUS_LABELS = {
    UPCOMING: '예정',
    ONGOING: '진행 중',
    ENDED: '종료',
};

// 상세 정보(EventInfoRes) 항목 표시 이름 (이 순서대로 표시)
const INFO_LABELS = {
    eventplace: '행사 장소',
    placeinfo: '위치 안내',
    playtime: '공연 시간',
    usetimefestival: '이용 요금',
    discountinfofestival: '할인 정보',
    agelimit: '관람 연령',
    bookingplace: '예매처',
    program: '프로그램',
    eventhomepage: '홈페이지',
    sponsor1: '주최',
    sponsor1tel: '주최 연락처',
    sponsor2: '주관',
    sponsor2tel: '주관 연락처',
};

/**
 * (tag, options, children) -> HTMLElement
 * 요소 생성 도우미
 * options: { className, text, attrs: { 속성: 값 } }
 * children: 자식 요소 배열 (null은 건너뜀)
 */
function el(tag, { className, text, attrs } = {}, children = []) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    for (const [name, value] of Object.entries(attrs ?? {})) {
        node.setAttribute(name, value);
    }
    for (const child of children) {
        if (child) node.append(child);
    }
    return node;
}

/**
 * (value) -> string
 * TourAPI 값에 섞인 HTML을 일반 텍스트로 변환 (<br>은 줄바꿈, 나머지 태그는 제거)
 * 줄바꿈을 보이려면 해당 요소에 CSS white-space: pre-line 적용
 */
function toPlainText(value) {
    return String(value)
        .replace(/<br\s*\/?>/gi, '\n')
        .replace(/<[^>]+>/g, '')
        .replace(/&nbsp;/g, ' ')
        .replace(/&amp;/g, '&')
        .trim();
}

/**
 * (startDate, endDate) -> string
 * 기간 표시 ('2026-05-01 ~ 2026-05-03', 하루짜리는 날짜 하나)
 */
function formatPeriod(startDate, endDate) {
    return startDate === endDate ? startDate : `${startDate} ~ ${endDate}`;
}

/**
 * (region) -> string
 * 지역 표시 ('서울특별시 종로구')
 */
function formatRegion(region) {
    return `${region.sd_name} ${region.sgg_name}`;
}

/**
 * (target, nodes) -> void
 * target의 내용을 비우고 nodes로 교체
 */
function replace(target, ...nodes) {
    target.replaceChildren(...nodes.filter(Boolean));
}

// ---- 공통 상태 ----

/**
 * (target, message) -> void
 * 불러오는 중 표시
 */
export function renderLoading(target, message = '불러오는 중...') {
    replace(target, el('p', { className: 'loading', text: message }));
}

/**
 * (target, error) -> void
 * 에러 메시지 표시 (ApiError면 서버가 준 메시지 사용)
 */
export function renderError(target, error) {
    const message = error?.message || '알 수 없는 오류가 발생했습니다';
    replace(
        target,
        el('p', { className: 'error', text: message, attrs: { role: 'alert' } }),
    );
}

// ---- 지역 ----

/**
 * (target, regions, onSelect, selected) -> void
 * 지역 목록을 시도별로 묶어서 버튼으로 표시
 * 버튼을 누르면 onSelect(sdCode, sggCode) 호출 ('전체'는 (null, null), 시도 전체는 sggCode가 null)
 * selected: { sdCode, sggCode } 현재 선택된 지역 (강조 표시용)
 */
export function renderRegions(target, regions, onSelect, selected = {}) {
    const button = (label, sdCode, sggCode) => {
        const isSelected =
            (selected.sdCode ?? null) === sdCode && (selected.sggCode ?? null) === sggCode;
        const node = el('button', {
            className: isSelected ? 'region-button selected' : 'region-button',
            text: label,
            attrs: { type: 'button' },
        });
        node.addEventListener('click', () => onSelect(sdCode, sggCode));
        return node;
    };

    // 시도 코드별로 시군구 묶기 (서버가 코드 순으로 내려주므로 순서 유지)
    const groups = new Map();
    for (const region of regions) {
        if (!groups.has(region.sd_code)) {
            groups.set(region.sd_code, { name: region.sd_name, items: [] });
        }
        groups.get(region.sd_code).items.push(region);
    }

    const sections = [...groups.entries()].map(([sdCode, group]) =>
        el('section', { className: 'region-group' }, [
            el('div', { className: 'region-name', text: group.name }),
            el('div', { className: 'region-buttons' }, [
                button('전체', sdCode, null),
                ...group.items.map((r) => button(r.sgg_name, sdCode, r.sgg_code)),
            ]),
        ]),
    );

    replace(target, button('전국', null, null), ...sections);
}

// ---- 이벤트 목록 ----

/**
 * (event) -> HTMLElement
 * 이벤트 카드 하나 (썸네일, 상태, 제목, 기간, 지역, 주소), 누르면 상세 화면으로 이동
 */
function eventCard(event) {
    const thumbnail = event.thumbnail_url
        ? el('img', {
            className: 'event-thumbnail',
            attrs: { src: event.thumbnail_url, alt: event.title, loading: 'lazy' },
        })
        : el('div', { className: 'event-thumbnail empty', text: '이미지 없음' });

    return el('a', {
        className: 'event-card',
        attrs: { href: `event.html?id=${encodeURIComponent(event.event_id)}` },
    }, [
        thumbnail,
        el('div', { className: 'event-body' }, [
            el('span', {
                className: `event-status ${event.status.toLowerCase()}`,
                text: STATUS_LABELS[event.status],
            }),
            el('h3', { className: 'event-title', text: event.title }),
            el('p', {
                className: 'event-period',
                text: formatPeriod(event.start_date, event.end_date),
            }),
            el('p', { className: 'event-region', text: formatRegion(event.region) }),
            event.addr1 ? el('p', { className: 'event-address', text: event.addr1 }) : null,
        ]),
    ]);
}

/**
 * (target, eventList) -> void
 * 이벤트 목록(EventListRes)을 카드로 표시, 비어 있으면 안내 문구
 */
export function renderEventList(target, eventList) {
    if (eventList.items.length === 0) {
        replace(target, el('p', { className: 'empty', text: '조건에 맞는 행사가 없습니다' }));
        return;
    }
    replace(
        target,
        el('p', { className: 'event-count', text: `총 ${eventList.total_count}개` }),
        el('div', { className: 'event-list' }, eventList.items.map(eventCard)),
    );
}

/**
 * (target, eventList, onPage) -> void
 * 이전/다음 버튼과 현재 페이지 표시, 버튼을 누르면 onPage(이동할 페이지) 호출
 */
export function renderPagination(target, eventList, onPage) {
    const { page, size, total_count: total } = eventList;
    const lastPage = Math.max(1, Math.ceil(total / size));
    if (total === 0) {
        replace(target);
        return;
    }

    const button = (label, toPage, disabled) => {
        const node = el('button', {
            className: 'page-button',
            text: label,
            attrs: { type: 'button' },
        });
        node.disabled = disabled;
        node.addEventListener('click', () => onPage(toPage));
        return node;
    };

    replace(
        target,
        button('이전', page - 1, page <= 1),
        el('span', { className: 'page-info', text: `${page} / ${lastPage}` }),
        button('다음', page + 1, page >= lastPage),
    );
}

// ---- 이벤트 상세 ----

/**
 * (info) -> HTMLElement | null
 * 상세 정보(EventInfoRes)를 항목 이름/값 목록으로 표시, 값이 하나도 없으면 null
 */
function infoList(info) {
    if (!info) return null;
    const rows = Object.entries(INFO_LABELS)
        .filter(([key]) => info[key])
        .flatMap(([key, label]) => [
            el('dt', { text: label }),
            el('dd', { className: 'info-value', text: toPlainText(info[key]) }),
        ]);
    return rows.length ? el('dl', { className: 'event-info' }, rows) : null;
}

/**
 * (images) -> HTMLElement | null
 * 이미지 목록 (포스터를 맨 앞에), 없으면 null
 */
function imageGallery(images, title) {
    if (!images.length) return null;
    const sorted = [...images].sort((a, b) => Number(b.is_poster) - Number(a.is_poster));
    return el('div', { className: 'event-images' }, sorted.map((img) =>
        el('img', {
            className: img.is_poster ? 'event-image poster' : 'event-image',
            attrs: { src: img.image_url, alt: title, loading: 'lazy' },
        }),
    ));
}

/**
 * (target, detail) -> void
 * 이벤트 상세(EventDetailRes) 표시: 기본 정보, 상세 정보, 이미지
 */
export function renderEventDetail(target, detail) {
    const { event, info, images } = detail;
    const address = [event.addr1, event.addr2].filter(Boolean).join(' ');

    replace(
        target,
        el('article', { className: 'event-detail' }, [
            el('span', {
                className: `event-status ${event.status.toLowerCase()}`,
                text: STATUS_LABELS[event.status],
            }),
            el('h2', { className: 'event-title', text: event.title }),
            el('p', {
                className: 'event-period',
                text: formatPeriod(event.start_date, event.end_date),
            }),
            el('p', { className: 'event-region', text: formatRegion(event.region) }),
            address ? el('p', { className: 'event-address', text: address }) : null,
            imageGallery(images, event.title),
            infoList(info),
        ]),
    );
}
