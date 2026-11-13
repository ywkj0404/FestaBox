# =====================================================================================
# festa_box/repositories/region_repo.py
# Region 테이블 쿼리 (전체 조회, 일괄 upsert, 코드 존재 확인)
#
# services/sync_service.py, services/event_service.py에서 사용
# =====================================================================================

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from festa_box.models import Region


def list_all(db: Session) -> list[Region]:
    """
    (db) -> list[Region]
    지역 전체를 코드 순으로 조회
    """
    return list(db.scalars(select(Region).order_by(Region.sd_code, Region.sgg_code)))


def list_codes(db: Session) -> set[tuple[str, str]]:
    """
    (db) -> set[(sd_code, sgg_code)]
    등록된 지역 코드 쌍 전체 (이벤트 저장 전 지역 존재 확인용)
    """
    rows = db.execute(select(Region.sd_code, Region.sgg_code))
    return {(sd_code, sgg_code) for sd_code, sgg_code in rows}


def exists_sd_code(db: Session, sd_code: str) -> bool:
    """
    (db, sd_code) -> bool
    해당 시도 코드가 있는지 확인 (시군구는 상관없음)
    """
    return bool(db.scalar(select(exists().where(Region.sd_code == sd_code))))


def exists_code(db: Session, sd_code: str, sgg_code: str) -> bool:
    """
    (db, sd_code, sgg_code) -> bool
    해당 지역 코드가 있는지 확인
    """
    query = select(
        exists().where(Region.sd_code == sd_code, Region.sgg_code == sgg_code)
    )
    return bool(db.scalar(query))


def upsert_many(db: Session, regions: list[Region]) -> None:
    """
    (db, regions) -> None
    지역 코드 기준 upsert, 이미 있으면 이름만 갱신 (commit은 호출한 쪽에서)
    """
    if not regions:
        return

    rows = [
        {
            "sd_code": r.sd_code,
            "sd_name": r.sd_name,
            "sgg_code": r.sgg_code,
            "sgg_name": r.sgg_name,
        }
        for r in regions
    ]
    stmt = insert(Region).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=[Region.sd_code, Region.sgg_code],
        set_={"sd_name": stmt.excluded.sd_name, "sgg_name": stmt.excluded.sgg_name},
    )
    db.execute(stmt)
