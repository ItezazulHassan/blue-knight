from datetime import datetime
from typing import Any

from pydantic import BaseModel


class SectionResponse(BaseModel):
    section_key: str
    version: int
    content: Any
    updated_at: datetime

    model_config = {"from_attributes": True}


class ReportResponse(BaseModel):
    report_id: int
    sections: list[SectionResponse]


class SectionUpdateRequest(BaseModel):
    content: dict


class SectionUpdateResponse(BaseModel):
    section_key: str
    version: int
    content: Any
    updated_at: datetime

    model_config = {"from_attributes": True}


class EditResponse(BaseModel):
    id: int
    version_before: int
    version_after: int
    content_before: Any
    content_after: Any
    editor_user_id: int
    source: str
    ts: datetime

    model_config = {"from_attributes": True}


class EditHistoryResponse(BaseModel):
    edits: list[EditResponse]
    next_cursor: str | None


class AIRewriteRequest(BaseModel):
    instruction: str


class RevertResponse(BaseModel):
    version: int
    content: Any
