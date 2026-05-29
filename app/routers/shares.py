from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import ReportAccess, get_db, get_report_access
from app.schemas.shares import CreateShareRequest, ShareListResponse, ShareResponse
from app.services import shares as shares_service

router = APIRouter()


@router.post("/{report_id}/shares", status_code=201, response_model=ShareResponse)
async def create_share(
    report_id: int,
    body: CreateShareRequest,
    access: ReportAccess = Depends(get_report_access),
    db: AsyncSession = Depends(get_db),
) -> ShareResponse:
    if not access.is_owner:
        raise HTTPException(status_code=403, detail="Only the report owner can manage shares")
    share = await shares_service.create_share(
        db,
        report_id=report_id,
        actor_user_id=access.user_id,
        actor_org_id=access.org_id,
        target_user_id=body.target_user_id,
        permission=body.permission,
    )
    await db.commit()
    return ShareResponse.model_validate(share)


@router.delete("/{report_id}/shares/{share_id}", status_code=204)
async def revoke_share(
    report_id: int,
    share_id: int,
    access: ReportAccess = Depends(get_report_access),
    db: AsyncSession = Depends(get_db),
) -> None:
    if not access.is_owner:
        raise HTTPException(status_code=403, detail="Only the report owner can manage shares")
    await shares_service.revoke_share(db, report_id=report_id, share_id=share_id, actor_user_id=access.user_id)
    await db.commit()


@router.get("/{report_id}/shares", response_model=ShareListResponse)
async def list_shares(
    report_id: int,
    access: ReportAccess = Depends(get_report_access),
    db: AsyncSession = Depends(get_db),
) -> ShareListResponse:
    if not access.is_owner:
        raise HTTPException(status_code=403, detail="Only the report owner can manage shares")
    shares = await shares_service.list_shares(db, report_id=report_id, actor_user_id=access.user_id)
    return ShareListResponse(shares=[ShareResponse.model_validate(s) for s in shares])
