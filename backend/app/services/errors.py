class DomainError(Exception):
    """Base class for business rule violations."""


class NotFoundError(DomainError):
    """The record does not exist in this organization."""


class EligibilityError(DomainError):
    """The device or software version may not be evaluated."""


class LastAdminError(DomainError):
    """The change would leave an organization without an ADMIN."""


class RevisionError(DomainError):
    """The change is not allowed on this software revision."""


class AuditActorError(DomainError):
    """The audit actor is not a member of the organization."""
