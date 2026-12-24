"""Idempotent seeder for default RBAC roles and permissions."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import PERMISSION_METADATA, ROLE_DEFINITIONS
from app.models.identity import Permission, Role, RolePermission


def seed_rbac(db: Session) -> dict[str, int]:
    """Ensure all system permissions, roles, and role-permission links exist."""
    existing_perms = {
        p.code: p for p in db.scalars(select(Permission)).all()
    }
    created_perms = 0
    for code, (category, description) in PERMISSION_METADATA.items():
        if code.value not in existing_perms:
            perm = Permission(code=code.value, category=category, description=description)
            db.add(perm)
            db.flush()
            existing_perms[code.value] = perm
            created_perms += 1

    existing_roles = {r.name: r for r in db.scalars(select(Role)).all()}
    created_roles = 0
    created_links = 0

    for role_name, (display_name, description, perm_codes) in ROLE_DEFINITIONS.items():
        role = existing_roles.get(role_name.value)
        if role is None:
            role = Role(
                name=role_name.value,
                display_name=display_name,
                description=description,
                is_system=True,
            )
            db.add(role)
            db.flush()
            existing_roles[role_name.value] = role
            created_roles += 1

        existing_link_ids = set(
            db.scalars(
                select(RolePermission.permission_id).where(RolePermission.role_id == role.id)
            ).all()
        )
        for pcode in perm_codes:
            perm = existing_perms[pcode.value]
            if perm.id not in existing_link_ids:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))
                created_links += 1

    db.commit()
    return {
        "permissions_created": created_perms,
        "roles_created": created_roles,
        "links_created": created_links,
    }


def get_role_by_name(db: Session, role_name: str) -> Role | None:
    """Return a Role by unique name, or None."""
    return db.scalar(select(Role).where(Role.name == role_name))


def get_role_permission_codes(db: Session, role_id: object) -> set[str]:
    """Return set of permission codes granted to a role ID."""
    stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role_id)
    )
    return set(db.scalars(stmt).all())
