// =====================================================================================
// web/index.js
// 메인 화면 동작: 지역 목록과 이벤트 목록을 불러와서 그리고, 지역/페이지 선택 처리
// 데이터 요청은 api.js, 화면 그리기는 render.js에 맡기고 여기서는 연결만 함
//
// index.html에서 사용
// =====================================================================================

import { state, fetchRegions, fetchEvents, fetchRegionEvents } from './api.js';
import {
    renderError,
    renderEventList,
    renderLoading,
    renderPagination,
    renderRegions,
} from './render.js';

// 화면 영역 (없는 영역은 그리지 않음)
const regionsEl = document.getElementById('regions');
const eventsEl = document.getElementById('events');
const paginationEl = document.getElementById('pagination');

// 현재 선택한 지역 (null이면 전국)
const selected = { sdCode: null, sggCode: null };

/**
 * 지역 목록을 불러와서 그림
 */
async function loadRegions() {
    if (!regionsEl) return;
    renderLoading(regionsEl);
    try {
        await fetchRegions();
        drawRegions();
    } catch (error) {
        renderError(regionsEl, error);
    }
}

/**
 * state.regions로 지역 목록을 다시 그림 (선택 표시 갱신용, 서버 요청 없음)
 */
function drawRegions() {
    renderRegions(regionsEl, state.regions, selectRegion, selected);
}

/**
 * (page) -> void
 * 선택한 지역의 이벤트 목록을 불러와서 그림 (지역을 고르지 않았으면 전체)
 */
async function loadEvents(page = 1) {
    if (!eventsEl) return;
    renderLoading(eventsEl);
    try {
        if (selected.sdCode) {
            await fetchRegionEvents(selected.sdCode, { sgg_code: selected.sggCode, page });
        } else {
            await fetchEvents({ page });
        }
        renderEventList(eventsEl, state.events);
        if (paginationEl) renderPagination(paginationEl, state.events, loadEvents);
    } catch (error) {
        renderError(eventsEl, error);
        if (paginationEl) paginationEl.replaceChildren();
    }
}

/**
 * (sdCode, sggCode) -> void
 * 지역 버튼을 눌렀을 때: 선택 표시를 바꾸고 1페이지부터 다시 조회
 */
function selectRegion(sdCode, sggCode) {
    selected.sdCode = sdCode;
    selected.sggCode = sggCode;
    drawRegions();
    loadEvents(1);
}

loadRegions();
loadEvents();
