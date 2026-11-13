# =====================================================================================
# scripts/run_sync.py
# 동기화 실행 진입점, OS 스케줄러(cron 등)로 매일 1회 실행
# - 이월된 작업이 오늘 실행 대상이면 이어서 처리
# - DB가 비어 있거나 INITIAL이 중단됐으면 INITIAL
# - 수요일(KST)이면 WEEKLY
#
# 실행: uv run python scripts/run_sync.py (APP_ENV로 .env 파일 선택, 기본 dev)
# 종료 코드: 0 = 완료/이월/할 일 없음, 1 = 중단(ABORTED) 또는 실패(FAILED)
# =====================================================================================

import logging
import sys

from festa_box.models.enums import SyncStatus
from festa_box.services.sync_service import run_sync_with_defaults

# 관리자 확인이 필요한 종료 상태
FAILURE_STATUSES = (SyncStatus.ABORTED, SyncStatus.FAILED)


def main() -> int:
    """
    () -> int
    동기화를 한 번 실행하고 결과를 로그로 남긴 뒤 종료 코드 반환
    """
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    job = run_sync_with_defaults()

    if job is None:
        logging.info("실행할 동기화가 없습니다")
        return 0
    logging.info(
        "동기화 결과: %s %s (step=%s, last_error_code=%s)",
        job.job_type,
        job.status,
        job.step,
        job.last_error_code,
    )
    return 1 if job.status in FAILURE_STATUSES else 0


if __name__ == "__main__":
    sys.exit(main())
