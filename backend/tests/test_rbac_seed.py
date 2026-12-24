"""Unit tests for RBAC definitions and idempotent database seeding."""

import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.rbac import ALL_PERMISSIONS, ROLE_DEFINITIONS, PermissionCode, RoleName
from app.db.base import Base
from app.db.session import create_db_engine
from app.services.rbac_seed import get_role_by_name, get_role_permission_codes, seed_rbac


@pytest.mark.unit
def test_seed_rbac_is_idempotent_and_enforces_least_privilege() -> None:
    engine = create_db_engine(Settings(database_url="sqlite:///:memory:"))
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        first = seed_rbac(db)
        assert first["roles_created"] == len(RoleName)
        assert first["permissions_created"] == len(ALL_PERMISSIONS)
        assert first["links_created"] > 0

        # Running twice creates nothing new
        second = seed_rbac(db)
        assert second == {"permissions_created": 0, "roles_created": 0, "links_created": 0}

        viewer = get_role_by_name(db, RoleName.DATA_VIEWER.value)
        assert viewer is not None
        viewer_perms = get_role_permission_codes(db, viewer.id)
        assert PermissionCode.DATASET_VIEW.value in viewer_perms
        assert PermissionCode.DATASET_DELETE.value not in viewer_perms
        assert PermissionCode.USER_MANAGE.value not in viewer_perms

        auditor = get_role_by_name(db, RoleName.AUDITOR.value)
        assert auditor is not None
        auditor_perms = get_role_permission_codes(db, auditor.id)
        assert PermissionCode.AUDIT_VIEW.value in auditor_perms
        assert PermissionCode.DATASET_UPLOAD.value not in auditor_perms

        org_admin = get_role_by_name(db, RoleName.ORG_ADMIN.value)
        assert org_admin is not None
        assert len(get_role_permission_codes(db, org_admin.id)) == len(ALL_PERMISSIONS)
        assert len(ROLE_DEFINITIONS) == 7

    engine.dispose()
