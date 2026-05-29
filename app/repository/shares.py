from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import ReportShare


async def create_share(
    db: AsyncSession,
    report_id: int,
    target_user_id: int,
    permission: str,
    granted_by_user_id: int,
) -> ReportShare | None:
    result = await db.execute(
        text("""
            INSERT INTO report_shares (report_id, target_user_id, permission, granted_by_user_id)
            VALUES (:report_id, :target_user_id, CAST(:permission AS share_permission), :granted_by)
            ON CONFLICT DO NOTHING
            RETURNING id, report_id, target_user_id, permission, granted_by_user_id, created_at, revoked_at
        """),
        {
            "report_id": report_id,
            "target_user_id": target_user_id,
            "permission": permission,
            "granted_by": granted_by_user_id,
        },
    )
    row = result.first()
    if row is None:
        return None
    return ReportShare(
        id=row.id,
        report_id=row.report_id,
        target_user_id=row.target_user_id,
        permission=row.permission,
        granted_by_user_id=row.granted_by_user_id,
        created_at=row.created_at,
        revoked_at=row.revoked_at,
    )


async def revoke_share(db: AsyncSession, report_id: int, share_id: int) -> None:
    await db.execute(
        text("""
            UPDATE report_shares
            SET revoked_at = now()
            WHERE id = :share_id AND report_id = :report_id AND revoked_at IS NULL
        """),
        {"share_id": share_id, "report_id": report_id},
    )


async def list_active_shares(db: AsyncSession, report_id: int) -> list[ReportShare]:
    result = await db.execute(
        text("""
            SELECT id, report_id, target_user_id, permission, granted_by_user_id, created_at, revoked_at
            FROM report_shares
            WHERE report_id = :report_id AND revoked_at IS NULL
            ORDER BY created_at
        """),
        {"report_id": report_id},
    )
    shares = []
    for row in result.fetchall():
        shares.append(ReportShare(
            id=row.id,
            report_id=row.report_id,
            target_user_id=row.target_user_id,
            permission=row.permission,
            granted_by_user_id=row.granted_by_user_id,
            created_at=row.created_at,
            revoked_at=row.revoked_at,
        ))
    return shares


async def get_user_org(db: AsyncSession, user_id: int) -> int | None:
    result = await db.execute(
        text("SELECT org_id FROM users WHERE id = :user_id"),
        {"user_id": user_id},
    )
    row = result.first()
    return row.org_id if row else None
