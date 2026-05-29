import base64
import json
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import ReportSection, ReportSectionEdit


async def get_section(db: AsyncSession, report_id: int, section_key: str) -> ReportSection | None:
    result = await db.execute(
        text("""
            SELECT id, report_id, section_key, content, version, updated_at, updated_by_user_id
            FROM report_sections
            WHERE report_id = :report_id AND section_key = :section_key
        """),
        {"report_id": report_id, "section_key": section_key},
    )
    row = result.first()
    if row is None:
        return None
    return _row_to_section(row)


async def list_sections(db: AsyncSession, report_id: int) -> list[ReportSection]:
    result = await db.execute(
        text("""
            SELECT id, report_id, section_key, content, version, updated_at, updated_by_user_id
            FROM report_sections
            WHERE report_id = :report_id
            ORDER BY section_key
        """),
        {"report_id": report_id},
    )
    return [_row_to_section(row) for row in result.fetchall()]


async def write_section_cte(
    db: AsyncSession,
    report_id: int,
    section_key: str,
    content: dict,
    expected_version: int,
    user_id: int,
    content_before: dict,
    source: str,
) -> ReportSection | None:
    """
    Single CTE round-trip: UPDATE report_sections + INSERT INTO report_section_edits.
    Returns None if expected_version doesn't match (optimistic lock miss → 412).
    """
    result = await db.execute(
        text("""
            WITH updated AS (
                UPDATE report_sections
                SET content = CAST(:content AS jsonb),
                    version = version + 1,
                    updated_at = now(),
                    updated_by_user_id = :user_id
                WHERE report_id = :report_id
                  AND section_key = :section_key
                  AND version = :expected_version
                RETURNING id, report_id, section_key, content, version, updated_at, updated_by_user_id
            ),
            logged AS (
                INSERT INTO report_section_edits
                    (report_id, section_key, version_before, version_after,
                     content_before, content_after, editor_user_id, source)
                SELECT
                    :report_id,
                    :section_key,
                    :expected_version,
                    updated.version,
                    CAST(:content_before AS jsonb),
                    CAST(:content AS jsonb),
                    :user_id,
                    CAST(:source AS edit_source)
                FROM updated
                RETURNING id
            )
            SELECT * FROM updated
        """),
        {
            "report_id": report_id,
            "section_key": section_key,
            "content": json.dumps(content),
            "expected_version": expected_version,
            "user_id": user_id,
            "content_before": json.dumps(content_before),
            "source": source,
        },
    )
    row = result.first()
    if row is None:
        return None
    return _row_to_section(row)


async def get_edit(
    db: AsyncSession, edit_id: int, report_id: int, section_key: str
) -> ReportSectionEdit | None:
    result = await db.execute(
        text("""
            SELECT id, report_id, section_key, version_before, version_after,
                   content_before, content_after, editor_user_id, source, ts
            FROM report_section_edits
            WHERE id = :edit_id
        """),
        {"edit_id": edit_id},
    )
    row = result.first()
    if row is None:
        return None
    # 409 case: edit belongs to a different (report_id, section_key)
    if row.report_id != report_id or row.section_key != section_key:
        return None
    return _row_to_edit(row)


async def get_edit_by_id(db: AsyncSession, edit_id: int) -> ReportSectionEdit | None:
    """Get an edit by ID only — used for cross-section-key validation in revert."""
    result = await db.execute(
        text("""
            SELECT id, report_id, section_key, version_before, version_after,
                   content_before, content_after, editor_user_id, source, ts
            FROM report_section_edits
            WHERE id = :edit_id
        """),
        {"edit_id": edit_id},
    )
    row = result.first()
    return _row_to_edit(row) if row else None


def _encode_cursor(ts: datetime, edit_id: int) -> str:
    ts_str = ts.isoformat()
    raw = f"{ts_str}:{edit_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[str, int]:
    raw = base64.urlsafe_b64decode(cursor.encode()).decode()
    ts_str, id_str = raw.rsplit(":", 1)
    return ts_str, int(id_str)


async def list_edits(
    db: AsyncSession,
    report_id: int,
    section_key: str,
    limit: int,
    cursor: str | None,
) -> tuple[list[ReportSectionEdit], str | None]:
    if cursor:
        ts_str, last_id = _decode_cursor(cursor)
        result = await db.execute(
            text("""
                SELECT id, report_id, section_key, version_before, version_after,
                       content_before, content_after, editor_user_id, source, ts
                FROM report_section_edits
                WHERE report_id = :report_id AND section_key = :section_key
                  AND (ts, id) < (CAST(:ts AS timestamptz), :last_id)
                ORDER BY ts DESC, id DESC
                LIMIT :limit
            """),
            {
                "report_id": report_id,
                "section_key": section_key,
                "ts": ts_str,
                "last_id": last_id,
                "limit": limit + 1,
            },
        )
    else:
        result = await db.execute(
            text("""
                SELECT id, report_id, section_key, version_before, version_after,
                       content_before, content_after, editor_user_id, source, ts
                FROM report_section_edits
                WHERE report_id = :report_id AND section_key = :section_key
                ORDER BY ts DESC, id DESC
                LIMIT :limit
            """),
            {"report_id": report_id, "section_key": section_key, "limit": limit + 1},
        )

    rows = result.fetchall()
    has_more = len(rows) > limit
    rows = rows[:limit]
    edits = [_row_to_edit(row) for row in rows]

    next_cursor = None
    if has_more and rows:
        last = rows[-1]
        next_cursor = _encode_cursor(last.ts, last.id)

    return edits, next_cursor


def _row_to_section(row) -> ReportSection:
    return ReportSection(
        id=row.id,
        report_id=row.report_id,
        section_key=row.section_key,
        content=row.content,
        version=row.version,
        updated_at=row.updated_at,
        updated_by_user_id=row.updated_by_user_id,
    )


def _row_to_edit(row) -> ReportSectionEdit:
    return ReportSectionEdit(
        id=row.id,
        report_id=row.report_id,
        section_key=row.section_key,
        version_before=row.version_before,
        version_after=row.version_after,
        content_before=row.content_before,
        content_after=row.content_after,
        editor_user_id=row.editor_user_id,
        source=row.source,
        ts=row.ts,
    )
