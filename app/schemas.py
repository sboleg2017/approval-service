from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class SourceType(StrEnum):
    publication = "publication"
    scenario = "scenario"
    edit = "edit"
    external = "external"


class RequestStatus(StrEnum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    canceled = "canceled"


class ApprovalCreate(BaseModel):
    source_type: SourceType = Field(alias="sourceType")
    source_id: str = Field(min_length=1, max_length=128, alias="sourceId")
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    reviewer_user_ids: list[str] = Field(
        min_length=1,
        max_length=50,
        alias="reviewerUserIds",
    )


class ApproveRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)


class RejectRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


class CancelRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


class ApprovalResponse(BaseModel):
    id: str
    workspace_id: str = Field(alias="workspaceId")
    source_type: SourceType = Field(alias="sourceType")
    source_id: str = Field(alias="sourceId")
    title: str
    description: str | None
    reviewer_user_ids: list[str] = Field(alias="reviewerUserIds")
    status: RequestStatus
    created_by: str = Field(alias="createdBy")
    decided_by: str | None = Field(alias="decidedBy")
    decision_comment: str | None = Field(alias="decisionComment")
    decision_reason: str | None = Field(alias="decisionReason")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")
    decided_at: datetime | None = Field(alias="decidedAt")

    model_config = {"populate_by_name": True}


class ApprovalListResponse(BaseModel):
    items: list[ApprovalResponse]
