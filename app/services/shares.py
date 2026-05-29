import logging

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.middleware.request_id import request_id_var
from app.models.db import ReportShare
from app.repository import shares as shares_repo

logger = logging.getLogger(__name__)


async def create_share(
    db: AsyncSession,
    report_id: int,
    actor_user_id: int,
    actor_org_id: int,
    target_user_id: int,
    permission: str,
) -> ReportShare:
    target_org = await shares_repo.get_user_org(db, target_user_id)
    if target_org is None:
        raise HTTPException(status_code=404, detail="Target user not found")
    if target_org != actor_org_id:
        raise HTTPException(status_code=403, detail="Cannot share with user from a different organisation")

    share = await shares_repo.create_share(db, report_id, target_user_id, permission, actor_user_id)
    if share is None:
        raise HTTPException(status_code=409, detail="An active share already exists for this user")

    logger.info(
        "share.created",
        extra={
            "request_id": request_id_var.get(),
            "user_id": actor_user_id,
            "report_id": report_id,
            "event": "share.created",
        },
    )
    return share


async def revoke_share(
    db: AsyncSession,
    report_id: int,
    share_id: int,
    actor_user_id: int,
) -> None:
    await shares_repo.revoke_share(db, report_id=report_id, share_id=share_id)
    logger.info(
        "share.revoked",
        extra={
            "request_id": request_id_var.get(),
            "user_id": actor_user_id,
            "report_id": report_id,
            "event": "share.revoked",
        },
    )


async def list_shares(
    db: AsyncSession,
    report_id: int,
    actor_user_id: int,
) -> list[ReportShare]:
    return await shares_repo.list_active_shares(db, report_id)
