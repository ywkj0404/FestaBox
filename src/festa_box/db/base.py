# =====================================================================================
# festa_box/db/base.py
# 모든 ORM 모델이 상속하는 SQLAlchemy DeclarativeBase 정의
#
# models/에서 사용, main.py에서 Base.metadata로 테이블 생성
# =====================================================================================

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """
    ORM 모델의 공통 부모 클래스
    상속한 모델의 테이블 정보가 Base.metadata에 모임
    """
