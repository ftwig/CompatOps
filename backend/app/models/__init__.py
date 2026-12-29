# Import all models here so Alembic can discover their metadata.
from app.models.entities import (
    AuditLog,
    CompatibilityCheck,
    CompatibilityCheckItem,
    Device,
    Membership,
    OperatingSystem,
    Organization,
    RefreshSession,
    RequirementEvidence,
    SoftwareProduct,
    SoftwareVersion,
    SupportedOperatingSystem,
    User,
    VersionRequirement,
)

__all__ = [
    "AuditLog",
    "CompatibilityCheck",
    "CompatibilityCheckItem",
    "Device",
    "Membership",
    "OperatingSystem",
    "Organization",
    "RefreshSession",
    "RequirementEvidence",
    "SoftwareProduct",
    "SoftwareVersion",
    "SupportedOperatingSystem",
    "User",
    "VersionRequirement",
]
