"""Unit tests for identity, organization, and RBAC ORM models."""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.base import Base
from app.db.session import create_db_engine
from app.models import Membership, Organization, Permission, Role, RolePermission, User


@pytest.mark.unit
def test_identity_models_and_unique_constraints() -> None:
    engine = create_db_engine(Settings(database_url="sqlite:///:memory:"))
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        org = Organization(name="Acme Corp", slug="acme-corp")
        user = User(email="alice@acme.test", full_name="Alice", password_hash="hashed")
        role = Role(name="data_analyst", display_name="Data Analyst")
        perm = Permission(code="dataset:view", category="dataset")
        db.add_all([org, user, role, perm])
        db.flush()

        db.add(RolePermission(role_id=role.id, permission_id=perm.id))
        db.add(Membership(user_id=user.id, organization_id=org.id, role_id=role.id))
        db.commit()

        assert len(org.memberships) == 1
        assert len(role.role_permissions) == 1

        # Duplicate membership in same org must violate unique constraint
        db.add(Membership(user_id=user.id, organization_id=org.id, role_id=role.id))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    engine.dispose()
