"""PostgreSQL tests for revision 0002 and the service layer."""

import threading
import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from sqlalchemy import Engine, delete, func, select, text
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    CompatibilityCheck,
    CompatibilityCheckItem,
    Membership,
    Organization,
    RequirementEvidence,
    SoftwareVersion,
    SupportedOperatingSystem,
    User,
    VersionRequirement,
)
from app.schemas.catalogue import RequirementInput
from app.schemas.device import DeviceStorage
from app.services.audit import record_audit_event
from app.services.catalogue import create_draft_revision, revise_version
from app.services.compatibility import evaluate_compatibility
from app.services.errors import (
    AuditActorError,
    EligibilityError,
    LastAdminError,
    NotFoundError,
    RevisionError,
)
from app.services.membership import change_member_role, remove_member
from tests.factories import Tenant, add, make_device, make_tenant, make_user, violates


def requirement(t: Tenant, **values: object) -> VersionRequirement:
    return VersionRequirement(
        organization_id=t.org.id,
        software_version_id=t.version.id,
        **(
            {
                "component": "CPU_CORES",
                "requirement_type": "MINIMUM",
                "severity": "MANDATORY",
                "expected_value": {"cores": 2},
            }
            | values
        ),
    )


def published_tenant(db: Session) -> Tenant:
    t = make_tenant(db)
    t.version.status = "PUBLISHED"
    db.flush()
    return t


def evaluate(db: Session, t: Tenant) -> CompatibilityCheck:
    return evaluate_compatibility(
        db, organization_id=t.org.id, device_id=t.device.id, software_version_id=t.version.id
    )


def member(db: Session, org: Organization, role: str = "ADMIN") -> Membership:
    user = make_user(db)
    return add(db, Membership(organization_id=org.id, user_id=user.id, role=role))


# Severity and uniqueness


def test_recommended_must_be_advisory(db: Session) -> None:
    t = make_tenant(db)
    add(db, requirement(t, requirement_type="RECOMMENDED", severity="ADVISORY"))
    with violates(db, "ck_version_requirements_recommended_advisory"):
        add(db, requirement(t, component="RAM", requirement_type="RECOMMENDED"))


def test_severity_has_no_default(db: Session) -> None:
    default = db.scalar(
        text(
            "SELECT column_default FROM information_schema.columns "
            "WHERE table_name = 'version_requirements' AND column_name = 'severity'"
        )
    )
    assert default is None
    with pytest.raises(ValidationError):
        RequirementInput(component="RAM", requirement_type="MINIMUM", expected_value={"mb": 1})
    with pytest.raises(ValidationError):
        RequirementInput(
            component="RAM",
            requirement_type="RECOMMENDED",
            severity="MANDATORY",
            expected_value={"mb": 1},
        )


def test_requirement_unique_per_component_and_type(db: Session) -> None:
    t = make_tenant(db)  # already has RAM MINIMUM
    with violates(db, "uq_version_requirements_version_component_type"):
        add(db, requirement(t, component="RAM", expected_value={"mb": 1}))


# Storage


@pytest.mark.parametrize(
    ("total", "available", "constraint"),
    [
        (0, None, "ck_devices_storage_total_positive"),
        (-1, None, "ck_devices_storage_total_positive"),
        (None, -1, "ck_devices_storage_available_non_negative"),
        (10, 11, "ck_devices_storage_available_within_total"),
    ],
)
def test_invalid_storage(db: Session, total, available, constraint: str) -> None:
    t = make_tenant(db)
    with violates(db, constraint):
        make_device(
            db,
            t.org,
            t.os,
            hostname="s",
            storage_total_mb=total,
            storage_available_mb=available,
        )


@pytest.mark.parametrize(("total", "available"), [(None, None), (10, None), (None, 5), (10, 0)])
def test_valid_storage(db: Session, total, available) -> None:
    t = make_tenant(db)
    make_device(
        db, t.org, t.os, hostname="s", storage_total_mb=total, storage_available_mb=available
    )
    DeviceStorage(storage_total_mb=total, storage_available_mb=available)


def test_storage_schema_rejects_available_above_total() -> None:
    with pytest.raises(ValidationError):
        DeviceStorage(storage_total_mb=10, storage_available_mb=11)


# Evaluation


def test_evaluation_records_check_and_items(db: Session) -> None:
    t = published_tenant(db)
    check = evaluate(db, t)
    results = dict(
        db.execute(
            select(CompatibilityCheckItem.component, CompatibilityCheckItem.result).where(
                CompatibilityCheckItem.compatibility_check_id == check.id
            )
        ).all()
    )
    assert check.overall_status == "COMPATIBLE"
    assert results == {"RAM": "PASS", "OPERATING_SYSTEM": "PASS"}
    assert check.requirements_snapshot["requirements"][0]["severity"] == "MANDATORY"


def test_deleted_device_is_rejected(db: Session) -> None:
    t = published_tenant(db)
    t.device.deleted_at = datetime.now(UTC)
    db.flush()
    with pytest.raises(EligibilityError):
        evaluate(db, t)


@pytest.mark.parametrize("status", ["DRAFT", "RETIRED"])
def test_unpublished_version_is_rejected(db: Session, status: str) -> None:
    t = make_tenant(db)
    t.version.status = status
    db.flush()
    with pytest.raises(EligibilityError):
        evaluate(db, t)
    assert db.scalar(select(func.count()).select_from(CompatibilityCheck)) == 0


def test_evaluation_is_tenant_scoped(db: Session) -> None:
    a, b = published_tenant(db), published_tenant(db)
    with pytest.raises(NotFoundError):
        evaluate_compatibility(
            db, organization_id=a.org.id, device_id=b.device.id, software_version_id=a.version.id
        )


def test_new_evaluation_preserves_history(db: Session) -> None:
    t = published_tenant(db)
    first = evaluate(db, t)
    t.device.ram_mb = 1024
    db.flush()
    second = evaluate(db, t)
    db.expire_all()
    assert first.id != second.id
    assert (first.overall_status, second.overall_status) == ("COMPATIBLE", "INCOMPATIBLE")
    assert first.device_snapshot["ram_mb"] == 8192
    assert second.device_snapshot["ram_mb"] == 1024


# Revisions

BIGGER_RAM = RequirementInput(
    component="RAM", requirement_type="MINIMUM", severity="MANDATORY", expected_value={"mb": 16384}
)


def test_published_revision_is_copied_not_modified(db: Session) -> None:
    t = published_tenant(db)
    add(
        db,
        RequirementEvidence(
            organization_id=t.org.id,
            version_requirement_id=t.requirement.id,
            source_title="Vendor doc",
            verified_at=datetime.now(UTC),
        ),
    )
    check = evaluate(db, t)
    draft = revise_version(
        db,
        organization_id=t.org.id,
        version_id=t.version.id,
        actor_user_id=None,
        set_requirements=[BIGGER_RAM],
    )
    db.expire_all()
    assert (draft.status, draft.revision) == ("DRAFT", 2)
    assert t.version.status == "PUBLISHED"
    assert t.requirement.expected_value == {"mb": 4096}
    assert check.software_version_id == t.version.id
    copy = db.scalars(
        select(VersionRequirement).where(VersionRequirement.software_version_id == draft.id)
    ).one()
    assert copy.expected_value == {"mb": 16384}
    systems = db.scalars(
        select(SupportedOperatingSystem).where(
            SupportedOperatingSystem.software_version_id == draft.id
        )
    ).all()
    assert [s.operating_system_id for s in systems] == [t.os.id]
    verified = dict(
        db.execute(
            select(
                RequirementEvidence.version_requirement_id, RequirementEvidence.verified_at
            ).where(RequirementEvidence.organization_id == t.org.id)
        ).all()
    )
    assert verified[t.requirement.id] is not None
    assert verified[copy.id] is None


def test_draft_is_edited_in_place(db: Session) -> None:
    t = make_tenant(db)
    result = revise_version(
        db,
        organization_id=t.org.id,
        version_id=t.version.id,
        actor_user_id=None,
        set_requirements=[BIGGER_RAM],
    )
    assert result.id == t.version.id
    with pytest.raises(RevisionError):
        create_draft_revision(
            db, organization_id=t.org.id, version_id=t.version.id, actor_user_id=None
        )


@pytest.mark.parametrize("failure", ["missing requirement", "outsider"])
def test_failed_revision_leaves_no_draft(db: Session, failure: str) -> None:
    t = published_tenant(db)
    kwargs: dict = {"actor_user_id": None, "set_requirements": [BIGGER_RAM]}
    if failure == "outsider":
        kwargs["actor_user_id"] = make_user(db).id
        error = AuditActorError
    else:
        kwargs["remove_requirements"] = [("GPU", "MINIMUM")]
        error = NotFoundError
    with pytest.raises(error):
        revise_version(db, organization_id=t.org.id, version_id=t.version.id, **kwargs)
    count = select(func.count()).select_from(SoftwareVersion)
    assert db.scalar(count.where(SoftwareVersion.product_id == t.product.id)) == 1


# Audit actor


def test_audit_actor_must_be_member_of_that_organization(db: Session) -> None:
    org, other = add(db, Organization(name="A")), add(db, Organization(name="B"))
    admin, outsider = member(db, org), member(db, other)

    def record(actor: uuid.UUID | None) -> AuditLog:
        return record_audit_event(
            db,
            organization_id=org.id,
            actor_user_id=actor,
            entity_type="org",
            entity_id=org.id,
            action="TEST",
        )

    assert record(admin.user_id).actor_user_id == admin.user_id
    assert record(None).actor_user_id is None
    with pytest.raises(AuditActorError):
        record(outsider.user_id)


def test_audit_history_survives_member_removal(db: Session) -> None:
    org = add(db, Organization(name="A"))
    member(db, org)
    leaver = member(db, org, "VIEWER")
    user_id = leaver.user_id
    remove_member(db, organization_id=org.id, user_id=user_id, actor_user_id=user_id)
    event = db.scalars(select(AuditLog).where(AuditLog.organization_id == org.id)).one()
    assert event.actor_user_id == user_id


# Last admin


def test_last_admin_cannot_be_removed_or_demoted(db: Session) -> None:
    org = add(db, Organization(name="A"))
    first, second = member(db, org), member(db, org)
    remove_member(db, organization_id=org.id, user_id=first.user_id, actor_user_id=None)
    with pytest.raises(LastAdminError):
        remove_member(db, organization_id=org.id, user_id=second.user_id, actor_user_id=None)
    with pytest.raises(LastAdminError):
        change_member_role(
            db,
            organization_id=org.id,
            user_id=second.user_id,
            role="VIEWER",
            actor_user_id=None,
        )
    assert second.role == "ADMIN"


def _remove(db: Session, org_id: uuid.UUID, user_id: uuid.UUID) -> None:
    remove_member(db, organization_id=org_id, user_id=user_id, actor_user_id=None)


def _demote(db: Session, org_id: uuid.UUID, user_id: uuid.UUID) -> None:
    change_member_role(
        db, organization_id=org_id, user_id=user_id, role="VIEWER", actor_user_id=None
    )


@pytest.mark.parametrize("change", [_remove, _demote])
def test_concurrent_admin_changes_keep_one_admin(engine: Engine, change) -> None:
    with Session(engine, expire_on_commit=False) as setup:
        org = add(setup, Organization(name="Concurrent"))
        first, second = member(setup, org), member(setup, org)
        setup.commit()
    outcome: list[BaseException | None] = []

    def other() -> None:
        try:
            with Session(engine) as session:
                session.execute(text("SET LOCAL lock_timeout = '10s'"))
                change(session, org.id, second.user_id)
                session.commit()
            outcome.append(None)
        except BaseException as error:  # reported to the main thread
            outcome.append(error)

    thread = threading.Thread(target=other)
    try:
        with Session(engine) as session:
            change(session, org.id, first.user_id)  # holds the organization lock
            thread.start()
            thread.join(timeout=0.5)
            assert thread.is_alive(), "the second change did not wait for the lock"
            session.commit()
        thread.join(timeout=15)
        assert not thread.is_alive()
        assert len(outcome) == 1 and isinstance(outcome[0], LastAdminError), outcome
    finally:
        if thread.ident is not None:
            thread.join(timeout=15)
        with Session(engine) as cleanup:
            cleanup.execute(delete(AuditLog).where(AuditLog.organization_id == org.id))
            cleanup.execute(delete(Organization).where(Organization.id == org.id))
            users = [first.user_id, second.user_id]
            cleanup.execute(delete(User).where(User.id.in_(users)))
            cleanup.commit()
