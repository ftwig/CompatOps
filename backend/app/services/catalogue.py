"""Catalogue changes. A PUBLISHED or RETIRED revision is never modified.

Changes to such a revision are applied to a new DRAFT copy. Services flush but do not commit.
Any future publish or retire operation must lock the version row FOR UPDATE as well.
"""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    RequirementEvidence,
    SoftwareProduct,
    SoftwareVersion,
    SupportedOperatingSystem,
    VersionRequirement,
)
from app.schemas.catalogue import RequirementInput, SupportedOSInput
from app.services.audit import record_audit_event
from app.services.errors import NotFoundError, RevisionError


def _get_version(
    db: Session, organization_id: uuid.UUID, version_id: uuid.UUID, *, lock: bool = False
) -> SoftwareVersion:
    query = select(SoftwareVersion).where(
        SoftwareVersion.id == version_id, SoftwareVersion.organization_id == organization_id
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    version = db.scalar(query)
    if version is None:
        raise NotFoundError("Software version not found.")
    return version


def _lock_product_and_version(
    db: Session, organization_id: uuid.UUID, version_id: uuid.UUID
) -> SoftwareVersion:
    """Lock order is always product, then version. The product lock serializes revisions."""
    product_id = _get_version(db, organization_id, version_id).product_id
    db.execute(
        select(SoftwareProduct.id).where(SoftwareProduct.id == product_id).with_for_update()
    )
    return _get_version(db, organization_id, version_id, lock=True)


def _copy_evidence(
    db: Session, organization_id: uuid.UUID, column: str, old_id: uuid.UUID, new_id: uuid.UUID
) -> None:
    rows = db.scalars(
        select(RequirementEvidence).where(getattr(RequirementEvidence, column) == old_id)
    ).all()
    for row in rows:
        db.add(
            RequirementEvidence(
                organization_id=organization_id,
                source_title=row.source_title,
                source_url=row.source_url,
                notes=row.notes,
                verified_at=row.verified_at,
                **{column: new_id},
            )
        )


def _unverify_evidence(db: Session, column: str, target_id: uuid.UUID) -> None:
    """Evidence verified the previous statement, so it needs checking again."""
    for row in db.scalars(
        select(RequirementEvidence).where(getattr(RequirementEvidence, column) == target_id)
    ):
        row.verified_at = None


def create_draft_revision(
    db: Session,
    *,
    organization_id: uuid.UUID,
    version_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
) -> SoftwareVersion:
    """Copy a released revision, with requirements, OS support and evidence, into a new DRAFT."""
    # A savepoint, so that a failure (such as a rejected actor) leaves no partial copy.
    with db.begin_nested():
        source = _lock_product_and_version(db, organization_id, version_id)
        if source.status == "DRAFT":
            raise RevisionError("This revision is already a DRAFT; edit it directly.")

        latest = db.scalar(
            select(func.max(SoftwareVersion.revision)).where(
                SoftwareVersion.product_id == source.product_id,
                SoftwareVersion.version_number == source.version_number,
            )
        )
        draft = SoftwareVersion(
            organization_id=organization_id,
            product_id=source.product_id,
            version_number=source.version_number,
            revision=latest + 1,
            status="DRAFT",
        )
        db.add(draft)
        db.flush()

        for old in db.scalars(
            select(VersionRequirement).where(VersionRequirement.software_version_id == source.id)
        ).all():
            new = VersionRequirement(
                organization_id=organization_id,
                software_version_id=draft.id,
                component=old.component,
                requirement_type=old.requirement_type,
                severity=old.severity,
                expected_value=dict(old.expected_value),
            )
            db.add(new)
            db.flush()
            _copy_evidence(db, organization_id, "version_requirement_id", old.id, new.id)

        for old_os in db.scalars(
            select(SupportedOperatingSystem).where(
                SupportedOperatingSystem.software_version_id == source.id
            )
        ).all():
            new_os = SupportedOperatingSystem(
                organization_id=organization_id,
                software_version_id=draft.id,
                operating_system_id=old_os.operating_system_id,
                support_status=old_os.support_status,
                notes=old_os.notes,
            )
            db.add(new_os)
            db.flush()
            _copy_evidence(
                db, organization_id, "supported_operating_system_id", old_os.id, new_os.id
            )

        record_audit_event(
            db,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            entity_type="software_version",
            entity_id=draft.id,
            action="CREATE_REVISION",
            new_values={"source_version_id": str(source.id), "revision": draft.revision},
        )
    return draft


def revise_version(
    db: Session,
    *,
    organization_id: uuid.UUID,
    version_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    set_requirements: Sequence[RequirementInput] = (),
    remove_requirements: Sequence[tuple[str, str]] = (),
    set_operating_systems: Sequence[SupportedOSInput] = (),
    remove_operating_systems: Sequence[uuid.UUID] = (),
) -> SoftwareVersion:
    """Apply changes and return the DRAFT that received them.

    A DRAFT is edited in place. Otherwise a new DRAFT revision is created first.
    Requirements are identified by (component, requirement_type).
    """
    if not (
        set_requirements or remove_requirements or set_operating_systems or remove_operating_systems
    ):
        raise ValueError("No changes were given.")
    requirement_keys = [(r.component, r.requirement_type) for r in set_requirements]
    requirement_keys += list(remove_requirements)
    os_keys = [o.operating_system_id for o in set_operating_systems]
    os_keys += list(remove_operating_systems)
    if len(set(requirement_keys)) != len(requirement_keys) or len(set(os_keys)) != len(os_keys):
        raise ValueError("Each requirement or operating system may be changed once per call.")

    # A savepoint, so that a failed change does not leave a half-built revision behind.
    with db.begin_nested():
        target = _lock_product_and_version(db, organization_id, version_id)
        if target.status != "DRAFT":
            target = create_draft_revision(
                db,
                organization_id=organization_id,
                version_id=version_id,
                actor_user_id=actor_user_id,
            )

        requirements = {
            (r.component, r.requirement_type): r
            for r in db.scalars(
                select(VersionRequirement).where(
                    VersionRequirement.software_version_id == target.id
                )
            )
        }
        for key in remove_requirements:
            if key not in requirements:
                raise NotFoundError(f"Requirement {key} not found.")
            db.delete(requirements[key])
        for data in set_requirements:
            row = requirements.get((data.component, data.requirement_type))
            if row is None:
                db.add(
                    VersionRequirement(
                        organization_id=organization_id,
                        software_version_id=target.id,
                        **data.model_dump(),
                    )
                )
            elif (row.expected_value, row.severity) != (data.expected_value, data.severity):
                row.expected_value = data.expected_value
                row.severity = data.severity
                _unverify_evidence(db, "version_requirement_id", row.id)

        systems = {
            o.operating_system_id: o
            for o in db.scalars(
                select(SupportedOperatingSystem).where(
                    SupportedOperatingSystem.software_version_id == target.id
                )
            )
        }
        for os_id in remove_operating_systems:
            if os_id not in systems:
                raise NotFoundError("Operating system support entry not found.")
            db.delete(systems[os_id])
        for entry in set_operating_systems:
            existing = systems.get(entry.operating_system_id)
            if existing is None:
                db.add(
                    SupportedOperatingSystem(
                        organization_id=organization_id,
                        software_version_id=target.id,
                        **entry.model_dump(),
                    )
                )
            elif (existing.support_status, existing.notes) != (entry.support_status, entry.notes):
                existing.support_status = entry.support_status
                existing.notes = entry.notes
                _unverify_evidence(db, "supported_operating_system_id", existing.id)

        record_audit_event(
            db,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            entity_type="software_version",
            entity_id=target.id,
            action="UPDATE",
            new_values={
                "set_requirements": [r.model_dump() for r in set_requirements],
                "remove_requirements": [list(key) for key in remove_requirements],
                "set_operating_systems": [o.model_dump(mode="json") for o in set_operating_systems],
                "remove_operating_systems": [str(i) for i in remove_operating_systems],
            },
        )
    return target
