"""Reusable audit event persistence service with recursive sensitive-field redaction."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import redact_sensitive
from app.models.governance import AuditEvent


def record_audit_event(
    db: Session,
    *,
    organization_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    actor_email: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    outcome: str = "success",
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
    commit: bool = True,
) -> AuditEvent:
    """Persist an audit trail event with automatic sensitive-field redaction.

    Never records raw passwords, tokens, API keys, or MFA secrets in ``details``.
    """
    safe_details = redact_sensitive(details or {})
    event = AuditEvent(
        organization_id=organization_id,
        actor_id=actor_id,
        actor_email=actor_email,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        ip_address=ip_address,
        details=safe_details if isinstance(safe_details, dict) else {},
    )
    db.add(event)
    if commit:
        db.commit()
    return event
