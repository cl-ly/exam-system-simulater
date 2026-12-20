from typing import Generic, Literal, TypeVar

from pydantic import BaseModel

T = TypeVar("T")

NO_ADMISSION_LABEL: Literal["无"] = "无"
IntOrNoAdmission = int | Literal["无"]
StrOrNoAdmission = str | Literal["无"]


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
