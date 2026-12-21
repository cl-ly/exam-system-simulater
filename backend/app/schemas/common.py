from typing import ClassVar, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, model_validator

T = TypeVar("T")

NO_ADMISSION_LABEL = None
IntOrNoAdmission = int | None
StrOrNoAdmission = str | None


class UpdatePayload(BaseModel):
    """A PUT may omit fields, but must not silently discard or null them."""
    model_config = ConfigDict(extra="forbid")
    nullable_fields: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def validate_changes(self):
        if not self.model_fields_set:
            raise ValueError("请至少提供一个可更新字段")
        for name in self.model_fields_set - self.nullable_fields:
            if getattr(self, name) is None:
                raise ValueError(f"{name} 不可为空")
        return self


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class MessageResponse(BaseModel):
    message: str


class ValidationIssue(BaseModel):
    entity: str
    record_id: str | int | None = None
    field: str
    code: str
    message: str


class HealthResponse(BaseModel):
    status: str
    database: str
