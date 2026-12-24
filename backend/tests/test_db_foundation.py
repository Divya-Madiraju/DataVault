"""Unit tests for database engine, session helpers, and base mixins."""

import pytest
from sqlalchemy import String
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.config import Settings
from app.db.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.db.session import check_db_health, create_db_engine


class _SampleItem(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "_test_sample_items"
    name: Mapped[str] = mapped_column(String(100), nullable=False)


@pytest.mark.unit
def test_sqlite_engine_and_mixins_work() -> None:
    engine = create_db_engine(Settings(database_url="sqlite:///:memory:"))
    Base.metadata.create_all(engine, tables=[_SampleItem.__table__])
    with Session(engine) as session:
        assert check_db_health(session) is True
        item = _SampleItem(name="alpha")
        session.add(item)
        session.commit()
        session.refresh(item)
        assert item.id is not None
        assert item.created_at is not None
        assert item.is_deleted is False
        item.deleted_at = utcnow()
        session.commit()
        assert item.is_deleted is True
    engine.dispose()
