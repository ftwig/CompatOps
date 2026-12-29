import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.models import (
    CompatibilityCheck,
    Device,
    OperatingSystem,
    Organization,
    RefreshSession,
    SoftwareProduct,
    SoftwareVersion,
    SupportedOperatingSystem,
    User,
    VersionRequirement,
)


def add[T: Base](db: Session, obj: T) -> T:
    db.add(obj)
    db.flush()
    return obj


@contextmanager
def violates(db: Session, constraint: str):
    """Assert that the block fails on exactly the named constraint or unique index."""
    savepoint = db.begin_nested()
    with pytest.raises(IntegrityError) as error:
        yield
        db.flush()
    savepoint.rollback()
    assert error.value.orig.diag.constraint_name == constraint


@dataclass
class Tenant:
    org: Organization
    os: OperatingSystem
    device: Device
    product: SoftwareProduct
    version: SoftwareVersion
    requirement: VersionRequirement
    supported_os: SupportedOperatingSystem


def make_user(db: Session, email: str | None = None) -> User:
    return add(
        db,
        User(
            email=email or f"{uuid.uuid4()}@example.com",
            password_hash="hash",
            full_name="Test User",
        ),
    )


def make_refresh_session(
    db: Session, user: User, family: uuid.UUID, **extra: Any
) -> RefreshSession:
    return add(
        db,
        RefreshSession(
            user_id=user.id,
            family_id=family,
            token_hash=str(uuid.uuid4()),
            expires_at=datetime.now(UTC) + timedelta(days=1),
            **extra,
        ),
    )


def make_device(db: Session, org: Organization, os_: OperatingSystem, **extra: Any) -> Device:
    values: dict[str, Any] = {
        "hostname": "host-1",
        "ram_mb": 8192,
        "cpu_cores": 4,
        "cpu_architecture": "x64",
    } | extra
    return add(db, Device(organization_id=org.id, os_id=os_.id, **values))


def make_tenant(db: Session) -> Tenant:
    org = add(db, Organization(name="Org"))
    os_ = add(db, OperatingSystem(family=str(uuid.uuid4())[:30], version="1", architecture="x64"))
    device = make_device(db, org, os_)
    product = add(db, SoftwareProduct(organization_id=org.id, name="Product", vendor="Vendor"))
    version = add(
        db, SoftwareVersion(organization_id=org.id, product_id=product.id, version_number="1.0")
    )
    requirement = add(
        db,
        VersionRequirement(
            organization_id=org.id,
            software_version_id=version.id,
            component="RAM",
            requirement_type="MINIMUM",
            severity="MANDATORY",
            expected_value={"mb": 4096},
        ),
    )
    supported = add(
        db,
        SupportedOperatingSystem(
            organization_id=org.id, software_version_id=version.id, operating_system_id=os_.id
        ),
    )
    return Tenant(org, os_, device, product, version, requirement, supported)


def make_check(db: Session, t: Tenant, **extra: Any) -> CompatibilityCheck:
    values: dict[str, Any] = {
        "organization_id": t.org.id,
        "device_id": t.device.id,
        "software_version_id": t.version.id,
        "overall_status": "COMPATIBLE",
        "engine_version": "1",
        "device_snapshot": {"ram_mb": t.device.ram_mb},
        "requirements_snapshot": {"items": [{"component": "RAM", "mb": 4096}]},
    } | extra
    return add(db, CompatibilityCheck(**values))
