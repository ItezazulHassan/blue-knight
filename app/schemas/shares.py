from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class CreateShareRequest(BaseModel):
    target_user_id: int
    permission: Literal["view", "edit"]


class ShareResponse(BaseModel):
    id: int
    report_id: int
    target_user_id: int
    permission: str
    granted_by_user_id: int
    created_at: datetime

    model_config = {"from_attributes": True}


class ShareListResponse(BaseModel):
    shares: list[ShareResponse]
