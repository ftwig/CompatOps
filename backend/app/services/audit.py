"""Append-only audit events. The actor must be a member when the event is written."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Membership, Organization
from app.services.errors import AuditActorError, NotFoundError


def record_audit_event(
    db: Session,
    *,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    entity_type: str,
    entity_id: uuid.UUID,
    action: str,
    old_values: dict[str, Any] | None = None,
    new_values: dict[str, Any] | None = None,
) -> AuditLog:
    """actor_user_id is None only for system events."""
    if actor_user_id is not None:
        # Lock order is always organization, then membership (see services/membership.py).
        organization = db.scalar(
            select(Organization.id)
            .where(Organization.id == organization_id)
            .with_for_update(read=True, key_share=True)
        )
        if organization is None:
            raise NotFoundError("Organization not found.")
        membership = db.scalar(
            select(Membership.id)
            .where(
                Membership.organization_id == organization_id,
                Membership.user_id == actor_user_id,
            )
            .with_for_update(read=True)
        )
        if membership is None:
            raise AuditActorError("The audit actor is not a member of this organization.")
    event = AuditLog(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        old_values=old_values,
        new_values=new_values,
    )
    db.add(event)
    db.flush()
    return event
