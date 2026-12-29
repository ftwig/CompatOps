import uuid

import pytest
from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    CompatibilityCheck,
    CompatibilityCheckItem,
    Membership,
    Organization,
    RequirementEvidence,
    SoftwareProduct,
    SoftwareVersion,
    SupportedOperatingSystem,
    VersionRequirement,
)
from tests.factories import (
    Tenant,
    add,
    make_check,
    make_device,
    make_refresh_session,
    make_tenant,
    make_user,
    violates,
)


def evidence(org_id: uuid.UUID, **targets: uuid.UUID) -> RequirementEvidence:
    return RequirementEvidence(organization_id=org_id, source_title="Vendor doc", **targets)


def item(t: Tenant, check: CompatibilityCheck, **extra: object) -> CompatibilityCheckItem:
    values: dict[str, object] = {
        "organization_id": t.org.id,
        "compatibility_check_id": check.id,
        "component": "RAM",
        "requirement_type": "MINIMUM",
        "expected_value": {"mb": 4096},
        "actual_value": {"mb": 8192},
        "result": "PASS",
        "explanation": "Enough RAM",
    } | extra
    return CompatibilityCheckItem(**values)


def test_email_unique_case_insensitively(db: Session) -> None:
    make_user(db, "Person@Example.com")
    with violates(db, "uq_users_email_lower"):
        make_user(db, "person@example.COM")


def test_active_hostname_unique_per_organization(db: Session) -> None:
    a, b = make_tenant(db), make_tenant(db)  # both use "host-1": allowed across tenants
    with violates(db, "uq_devices_org_hostname_active"):
        make_device(db, a.org, a.os, hostname="HOST-1")
    assert b.device.hostname == a.device.hostname


def test_soft_deleted_hostname_can_be_reused(db: Session) -> None:
    t = make_tenant(db)
    t.device.deleted_at = text("now()")
    db.flush()
    make_device(db, t.org, t.os, hostname="HOST-1")


def test_product_name_unique_per_organization(db: Session) -> None:
    a, _ = make_tenant(db), make_tenant(db)
    with violates(db, "uq_software_products_org_name_lower"):
        add(db, SoftwareProduct(organization_id=a.org.id, name="PRODUCT", vendor="Other"))


def test_membership_unique_and_roles(db: Session) -> None:
    org = add(db, Organization(name="Org"))
    users = [make_user(db) for _ in range(4)]
    for user, role in zip(users, ("ADMIN", "OPERATOR", "VIEWER"), strict=False):
        add(db, Membership(organization_id=org.id, user_id=user.id, role=role))
    with violates(db, "uq_memberships_org_user"):
        add(db, Membership(organization_id=org.id, user_id=users[0].id, role="VIEWER"))
    with violates(db, "ck_memberships_role"):
        add(db, Membership(organization_id=org.id, user_id=users[3].id, role="OWNER"))


@pytest.mark.parametrize(
    ("field", "value", "constraint"),
    [
        ("ram_mb", 0, "ck_devices_ram_positive"),
        ("ram_mb", -1, "ck_devices_ram_positive"),
        ("cpu_cores", 0, "ck_devices_cpu_cores_positive"),
        ("cpu_cores", -1, "ck_devices_cpu_cores_positive"),
        ("cpu_architecture", "mips", "ck_devices_cpu_architecture"),
    ],
)
def test_invalid_device_values(db: Session, field: str, value: object, constraint: str) -> None:
    t = make_tenant(db)
    with violates(db, constraint):
        make_device(db, t.org, t.os, hostname="other", **{field: value})


@pytest.mark.parametrize(
    ("field", "value", "constraint"),
    [
        ("revision", 0, "ck_software_versions_revision_positive"),
        ("revision", -1, "ck_software_versions_revision_positive"),
        ("status", "ARCHIVED", "ck_software_versions_status"),
    ],
)
def test_invalid_version_values(db: Session, field: str, value: object, constraint: str) -> None:
    t = make_tenant(db)
    with violates(db, constraint):
        add(
            db,
            SoftwareVersion(
                organization_id=t.org.id,
                product_id=t.product.id,
                version_number="2.0",
                **{field: value},
            ),
        )


@pytest.mark.parametrize(
    ("field", "value", "constraint"),
    [
        ("component", "DISPLAY", "ck_version_requirements_component"),
        ("requirement_type", "OPTIONAL", "ck_version_requirements_type"),
        ("severity", "FATAL", "ck_version_requirements_severity"),
        ("expected_value", [1], "ck_version_requirements_expected_object"),
    ],
)
def test_invalid_requirement_values(
    db: Session, field: str, value: object, constraint: str
) -> None:
    t = make_tenant(db)
    values = {
        "component": "RAM",
        "requirement_type": "MINIMUM",
        "severity": "MANDATORY",
        "expected_value": {"mb": 1},
    }
    with violates(db, constraint):
        add(
            db,
            VersionRequirement(
                organization_id=t.org.id,
                software_version_id=t.version.id,
                **(values | {field: value}),
            ),
        )


def test_duplicate_supported_os(db: Session) -> None:
    t = make_tenant(db)
    with violates(db, "uq_supported_os_version_os"):
        add(
            db,
            SupportedOperatingSystem(
                organization_id=t.org.id,
                software_version_id=t.version.id,
                operating_system_id=t.os.id,
            ),
        )


def test_evidence_needs_exactly_one_target(db: Session) -> None:
    t = make_tenant(db)
    add(db, evidence(t.org.id, version_requirement_id=t.requirement.id))
    add(db, evidence(t.org.id, supported_operating_system_id=t.supported_os.id))
    with violates(db, "ck_evidence_exactly_one_target"):
        add(db, evidence(t.org.id))
    with violates(db, "ck_evidence_exactly_one_target"):
        add(
            db,
            evidence(
                t.org.id,
                version_requirement_id=t.requirement.id,
                supported_operating_system_id=t.supported_os.id,
            ),
        )


def test_evidence_cannot_cross_tenants(db: Session) -> None:
    a, b = make_tenant(db), make_tenant(db)
    with violates(db, "fk_evidence_requirement_org"):
        add(db, evidence(a.org.id, version_requirement_id=b.requirement.id))
    with violates(db, "fk_evidence_supported_os_org"):
        add(db, evidence(a.org.id, supported_operating_system_id=b.supported_os.id))


def test_catalogue_children_cannot_cross_tenants(db: Session) -> None:
    a, b = make_tenant(db), make_tenant(db)
    with violates(db, "fk_software_versions_product_org"):
        add(
            db,
            SoftwareVersion(organization_id=a.org.id, product_id=b.product.id, version_number="9"),
        )
    with violates(db, "fk_version_requirements_version_org"):
        add(
            db,
            VersionRequirement(
                organization_id=a.org.id,
                software_version_id=b.version.id,
                component="GPU",
                requirement_type="MINIMUM",
                severity="MANDATORY",
                expected_value={},
            ),
        )
    with violates(db, "fk_supported_os_version_org"):
        add(
            db,
            SupportedOperatingSystem(
                organization_id=a.org.id,
                software_version_id=b.version.id,
                operating_system_id=a.os.id,
            ),
        )


def test_check_cannot_mix_tenants(db: Session) -> None:
    a, b = make_tenant(db), make_tenant(db)
    with violates(db, "fk_checks_software_version_org"):
        make_check(db, a, software_version_id=b.version.id)
    with violates(db, "fk_checks_device_org"):
        make_check(db, a, device_id=b.device.id)


def test_item_cannot_reference_other_tenants_check(db: Session) -> None:
    a, b = make_tenant(db), make_tenant(db)
    check_b = make_check(db, b)
    with violates(db, "fk_check_items_check_org"):
        add(db, item(a, check_b))


def test_check_item_rules(db: Session) -> None:
    t = make_tenant(db)
    check = make_check(db, t)
    add(db, item(t, check, actual_value=None, result="UNKNOWN"))
    with violates(db, "ck_check_items_actual_value_required"):
        add(db, item(t, check, actual_value=None))
    with violates(db, "ck_check_items_component"):
        add(db, item(t, check, component="DISPLAY"))
    with violates(db, "ck_check_items_os_pairing"):
        add(db, item(t, check, requirement_type="OS_SUPPORT"))
    with violates(db, "ck_check_items_result"):
        add(db, item(t, check, result="MAYBE"))


def test_snapshots_survive_device_changes(db: Session) -> None:
    t = make_tenant(db)
    check = make_check(db, t)
    row = add(db, item(t, check))
    t.device.ram_mb = 1024
    t.device.deleted_at = text("now()")
    db.commit()  # commits to a savepoint; the fixture still rolls everything back
    db.expire_all()
    assert t.device.ram_mb == 1024
    assert check.device_snapshot == {"ram_mb": 8192}
    assert row.actual_value == {"mb": 8192}


def test_history_blocks_hard_deletes(db: Session) -> None:
    t = make_tenant(db)
    check = make_check(db, t)
    add(db, item(t, check))
    with violates(db, "fk_checks_device_org"):
        db.execute(delete(type(t.device)).where(type(t.device).id == t.device.id))
    with violates(db, "fk_check_items_check_org"):
        db.execute(delete(CompatibilityCheck).where(CompatibilityCheck.id == check.id))
    with violates(db, "fk_software_versions_product_org"):
        db.execute(delete(SoftwareProduct).where(SoftwareProduct.id == t.product.id))


def test_organization_with_audit_history_cannot_be_deleted(db: Session) -> None:
    org = add(db, Organization(name="Org"))
    add(db, AuditLog(organization_id=org.id, entity_type="org", entity_id=org.id, action="CREATE"))
    with violates(db, "fk_audit_logs_organization_id"):
        db.execute(delete(Organization).where(Organization.id == org.id))


def test_user_with_membership_cannot_be_deleted(db: Session) -> None:
    org = add(db, Organization(name="Org"))
    user = make_user(db)
    add(db, Membership(organization_id=org.id, user_id=user.id, role="ADMIN"))
    with violates(db, "fk_memberships_user_id"):
        db.execute(delete(type(user)).where(type(user).id == user.id))


def test_refresh_session_replacement_rules(db: Session) -> None:
    alice, bob = make_user(db), make_user(db)
    family = uuid.uuid4()
    new = make_refresh_session(db, alice, family)
    old = make_refresh_session(db, alice, family, replaced_by_session_id=new.id)
    with violates(db, "fk_refresh_sessions_replaced_by"):
        make_refresh_session(db, bob, family, replaced_by_session_id=new.id)
    with violates(db, "fk_refresh_sessions_replaced_by"):
        make_refresh_session(db, alice, uuid.uuid4(), replaced_by_session_id=new.id)
    db.delete(new)
    db.flush()
    db.refresh(old)
    assert old.replaced_by_session_id is None
    assert old.user_id == alice.id


def test_explicit_none_is_sql_null(db: Session) -> None:
    org = add(db, Organization(name="Org"))
    log = add(
        db,
        AuditLog(
            organization_id=org.id,
            entity_type="org",
            entity_id=org.id,
            action="CREATE",
            old_values=None,
            new_values=None,
        ),
    )
    query = text("SELECT old_values IS NULL AND new_values IS NULL FROM audit_logs WHERE id = :id")
    assert db.scalar(query, {"id": log.id}) is True
