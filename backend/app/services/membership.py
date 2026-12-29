"""Membership changes. All role changes and removals must go through this module.

The organization row lock serializes changes per organization until the caller commits.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Membership, Organization
from app.services.audit import record_audit_event
from app.services.errors import LastAdminError, NotFoundError

ROLES = ("ADMIN", "OPERATOR", "VIEWER")


def _lock_membership(db: Session, organization_id: uuid.UUID, user_id: uuid.UUID) -> Membership:
    organization = db.scalar(
        select(Organization.id).where(Organization.id == organization_id).with_for_update()
    )
    if organization is None:
        raise NotFoundError("Organization not found.")
    membership = db.scalar(
        select(Membership)
        .where(Membership.organization_id == organization_id, Membership.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    if membership is None:
        raise NotFoundError("Membership not found.")
    return membership


def _require_another_admin(db: Session, membership: Membership) -> None:
    # Locking the admin rows too makes a stale REPEATABLE READ snapshot fail, not pass.
    admins = db.scalars(
        select(Membership.id)
        .where(
            Membership.organization_id == membership.organization_id,
            Membership.role == "ADMIN",
        )
        .with_for_update()
    ).all()
    if len(admins) <= 1:
        raise LastAdminError("An organization must keep at least one ADMIN.")


def change_member_role(
    db: Session,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    role: str,
    actor_user_id: uuid.UUID | None,
) -> Membership:
    if role not in ROLES:
        raise ValueError(f"Unknown role: {role}")
    membership = _lock_membership(db, organization_id, user_id)
    if membership.role == role:
        return membership
    if membership.role == "ADMIN":
        _require_another_admin(db, membership)
    record_audit_event(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        entity_type="membership",
        entity_id=membership.id,
        action="ROLE_CHANGE",
        old_values={"role": membership.role},
        new_values={"role": role},
    )
    membership.role = role
    db.flush()
    return membership


def remove_member(
    db: Session,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
) -> None:
    membership = _lock_membership(db, organization_id, user_id)
    if membership.role == "ADMIN":
        _require_another_admin(db, membership)
    # Written before the delete so that members can record their own departure.
    record_audit_event(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        entity_type="membership",
        entity_id=membership.id,
        action="REMOVE",
        old_values={"user_id": str(user_id), "role": membership.role},
    )
    db.delete(membership)
    db.flush()
