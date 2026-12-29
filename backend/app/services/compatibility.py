"""Compatibility evaluation. Writes a new check; never updates or deletes earlier ones.

Services flush but do not commit: the caller owns the transaction.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CompatibilityCheck,
    CompatibilityCheckItem,
    Device,
    SoftwareVersion,
    SupportedOperatingSystem,
    VersionRequirement,
)
from app.services.errors import EligibilityError, NotFoundError
from app.services.evaluation_rules import (
    ENGINE_VERSION,
    evaluate_os,
    evaluate_requirement,
    overall_status,
)

DEVICE_FIELDS = (
    "hostname",
    "manufacturer",
    "model",
    "ram_mb",
    "cpu_model",
    "cpu_cores",
    "cpu_architecture",
    "gpu_model",
    "storage_total_mb",
    "storage_available_mb",
)


def evaluate_compatibility(
    db: Session,
    *,
    organization_id: uuid.UUID,
    device_id: uuid.UUID,
    software_version_id: uuid.UUID,
) -> CompatibilityCheck:
    # FOR SHARE stops a concurrent soft delete or retirement until this transaction ends.
    device = db.scalar(
        select(Device)
        .where(Device.id == device_id, Device.organization_id == organization_id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )
    if device is None:
        raise NotFoundError("Device not found.")
    if device.deleted_at is not None:
        raise EligibilityError("A deleted device cannot be evaluated.")
    version = db.scalar(
        select(SoftwareVersion)
        .where(
            SoftwareVersion.id == software_version_id,
            SoftwareVersion.organization_id == organization_id,
        )
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )
    if version is None:
        raise NotFoundError("Software version not found.")
    if version.status != "PUBLISHED":
        raise EligibilityError(f"A {version.status} software version cannot be evaluated.")

    requirements = db.scalars(
        select(VersionRequirement)
        .where(VersionRequirement.software_version_id == version.id)
        .order_by(VersionRequirement.component, VersionRequirement.requirement_type)
    ).all()
    supported = db.scalars(
        select(SupportedOperatingSystem)
        .where(SupportedOperatingSystem.software_version_id == version.id)
        .order_by(SupportedOperatingSystem.operating_system_id)
    ).all()

    hardware = {field: getattr(device, field) for field in DEVICE_FIELDS}
    support = {str(row.operating_system_id): row.support_status for row in supported}
    items = [
        evaluate_requirement(
            r.component, r.requirement_type, r.severity, r.expected_value, hardware
        )
        for r in requirements
    ]
    items.append(evaluate_os(str(device.os_id), support))

    check = CompatibilityCheck(
        organization_id=organization_id,
        device_id=device.id,
        software_version_id=version.id,
        overall_status=overall_status(items),
        engine_version=ENGINE_VERSION,
        device_snapshot=hardware | {"os_id": str(device.os_id)},
        requirements_snapshot={
            "version": {
                "version_number": version.version_number,
                "revision": version.revision,
            },
            # Severity is kept here because check items have no column for it.
            "requirements": [
                {
                    "component": r.component,
                    "requirement_type": r.requirement_type,
                    "severity": r.severity,
                    "expected_value": r.expected_value,
                }
                for r in requirements
            ],
            "supported_operating_systems": support,
        },
    )
    db.add(check)
    db.flush()
    db.add_all(
        CompatibilityCheckItem(
            organization_id=organization_id,
            compatibility_check_id=check.id,
            component=item.component,
            requirement_type=item.requirement_type,
            expected_value=item.expected_value,
            actual_value=item.actual_value,
            result=item.result,
            explanation=item.explanation,
        )
        for item in items
    )
    db.flush()
    return check
