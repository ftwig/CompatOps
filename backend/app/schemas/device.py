from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DeviceStorage(BaseModel):
    """Storage fields of a device. Both may be unknown."""

    model_config = ConfigDict(extra="forbid")

    storage_total_mb: int | None = Field(default=None, gt=0, le=2_147_483_647)
    storage_available_mb: int | None = Field(default=None, ge=0, le=2_147_483_647)

    @model_validator(mode="after")
    def available_within_total(self) -> Self:
        if (
            self.storage_total_mb is not None
            and self.storage_available_mb is not None
            and self.storage_available_mb > self.storage_total_mb
        ):
            raise ValueError("storage_available_mb cannot exceed storage_total_mb")
        return self
