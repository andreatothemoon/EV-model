from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


ScoreValue = Field(ge=1, le=5)
EffortValue = Field(ge=1, le=5)


class EVModelBase(BaseModel):
    name: str
    weights: dict[str, float]

    @field_validator("weights")
    @classmethod
    def validate_weights(cls, value: dict[str, float]) -> dict[str, float]:
        if not value:
            raise ValueError("weights must not be empty")
        total = sum(value.values())
        if any(weight <= 0 for weight in value.values()):
            raise ValueError("weights must be positive")
        if round(total, 6) != 1.0:
            raise ValueError("weights must sum to 1.0")
        return value


class EVModelCreate(EVModelBase):
    pass


class EVModelRead(EVModelBase):
    id: int
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class FeatureBase(BaseModel):
    title: str
    description: str | None = None
    external_id: str | None = None
    effort: int = EffortValue


class FeatureCreate(FeatureBase):
    pass


class FeatureUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    external_id: str | None = None
    effort: int | None = Field(default=None, ge=1, le=5)


class ScoreBase(BaseModel):
    parameter_key: str
    value: int = ScoreValue


class ScoreCreate(ScoreBase):
    feature_id: int


class ScoreRead(ScoreBase):
    id: int

    class Config:
        from_attributes = True


class FeatureRead(FeatureBase):
    id: int
    created_at: datetime
    scores: list[ScoreRead] = []
    ev: float | None = None

    class Config:
        from_attributes = True


class BulkScoreUpsert(BaseModel):
    items: list[ScoreCreate]


class EVBreakdown(BaseModel):
    feature_id: int
    effort: int
    ev: float
    numerator: float
    components: list[dict[str, Any]]


class CSVPreviewRow(BaseModel):
    row_number: int
    data: dict[str, Any]
    errors: list[str] = []


class CSVPreviewResponse(BaseModel):
    rows: list[CSVPreviewRow]
    has_errors: bool


class CSVCommitResponse(BaseModel):
    created: int
    updated: int


class FeatureListResponse(BaseModel):
    items: list[FeatureRead]


class EVBreakdownRequest(BaseModel):
    model_id: int | None = None


class CSVImportRequest(BaseModel):
    model_id: int | None = None
