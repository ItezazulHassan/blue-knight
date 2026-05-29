from dataclasses import dataclass
from typing import AsyncGenerator

from fastapi import Depends, Header, HTTPException
from jose import JWTError, jwt
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.repository.base import AsyncSessionLocal


@dataclass(slots=True)
class CurrentUser:
    user_id: int
    org_id: int


@dataclass(slots=True)
class ReportAccess:
    user_id: int
    org_id: int
    is_owner: bool
    is_editor: bool
    is_viewer: bool


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def get_current_user(authorization: str | None = Header(default=None)) -> CurrentUser:
    if authorization is None or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid authorization header")
    token = authorization.removeprefix("Bearer ")
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
        user_id = payload.get("user_id")
        org_id = payload.get("org_id")
        if user_id is None or org_id is None:
            raise HTTPException(status_code=401, detail="Invalid token payload")
        return CurrentUser(user_id=int(user_id), org_id=int(org_id))
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def make_report_access_dependency(report_id_param: str = "report_id"):
    async def _get_report_access(
        report_id: int,
        current_user: CurrentUser = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> ReportAccess:
        result = await db.execute(
            text("""
                SELECT
                    mrr.user_id AS owner_id,
                    rs.permission AS share_permission
                FROM market_research_reports mrr
                LEFT JOIN report_shares rs
                    ON rs.report_id = mrr.id
                    AND rs.target_user_id = :user_id
                    AND rs.revoked_at IS NULL
                WHERE mrr.id = :report_id
            """),
            {"user_id": current_user.user_id, "report_id": report_id},
        )
        row = result.first()
        if row is None:
            raise HTTPException(status_code=403, detail="No access")

        is_owner = row.owner_id == current_user.user_id
        is_editor = row.share_permission == "edit"
        is_viewer = row.share_permission == "view"

        if not (is_owner or is_editor or is_viewer):
            raise HTTPException(status_code=403, detail="No access")

        return ReportAccess(
            user_id=current_user.user_id,
            org_id=current_user.org_id,
            is_owner=is_owner,
            is_editor=is_editor,
            is_viewer=is_viewer,
        )

    return _get_report_access


get_report_access = make_report_access_dependency()
