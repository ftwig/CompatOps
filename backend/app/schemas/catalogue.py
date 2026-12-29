import uuid
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from app.services.evaluation_rules import expected_value_error

Component = Literal["RAM", "CPU_CORES", "CPU_ARCHITECTURE", "GPU", "STORAGE"]
RequirementType = Literal["MINIMUM", "RECOMMENDED"]
Severity = Literal["MANDATORY", "ADVISORY"]
SupportStatus = Literal["SUPPORTED", "UNSUPPORTED", "LIMITED"]


class RequirementInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component: Component
    requirement_type: RequirementType
    severity: Severity  # required: there is no default
    expected_value: dict[str, Any]

    @model_validator(mode="after")
    def check_consistency(self) -> Self:
        if self.requirement_type == "RECOMMENDED" and self.severity != "ADVISORY":
            raise ValueError("A RECOMMENDED requirement must be ADVISORY")
        error = expected_value_error(self.component, self.expected_value)
        if error:
            raise ValueError(error)
        return self


class SupportedOSInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operating_system_id: uuid.UUID
    support_status: SupportStatus
    notes: str | None = None
