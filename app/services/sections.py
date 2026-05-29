import json
import logging

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm_client import LLMClient, LLMMessage
from app.middleware.request_id import request_id_var
from app.models.db import ReportSection, ReportSectionEdit
from app.repository import sections as sections_repo

logger = logging.getLogger(__name__)


async def get_report_sections(db: AsyncSession, report_id: int) -> list[ReportSection]:
    return await sections_repo.list_sections(db, report_id)


async def get_section(db: AsyncSession, report_id: int, section_key: str) -> ReportSection:
    section = await sections_repo.get_section(db, report_id, section_key)
    if section is None:
        raise HTTPException(status_code=404, detail="Section not found")
    return section


async def update_section(
    db: AsyncSession,
    report_id: int,
    section_key: str,
    content: dict,
    expected_version: int,
    user_id: int,
) -> ReportSection | None:
    existing = await sections_repo.get_section(db, report_id, section_key)
    if existing is None:
        raise HTTPException(status_code=404, detail="Section not found")

    result = await sections_repo.write_section_cte(
        db,
        report_id=report_id,
        section_key=section_key,
        content=content,
        expected_version=expected_version,
        user_id=user_id,
        content_before=existing.content,
        source="human",
    )

    if result is not None:
        _log_write(user_id, report_id, section_key, result.version, "section.updated", "human")

    return result


async def revert_section(
    db: AsyncSession,
    report_id: int,
    section_key: str,
    edit_id: int,
    user_id: int,
) -> ReportSection:
    # Fetch the edit regardless of section to distinguish 404 vs 409
    target_edit = await sections_repo.get_edit_by_id(db, edit_id)
    if target_edit is None:
        raise HTTPException(status_code=404, detail="Edit not found")
    if target_edit.report_id != report_id or target_edit.section_key != section_key:
        raise HTTPException(status_code=409, detail="Edit does not belong to this section")

    existing = await sections_repo.get_section(db, report_id, section_key)
    if existing is None:
        raise HTTPException(status_code=404, detail="Section not found")

    result = await sections_repo.write_section_cte(
        db,
        report_id=report_id,
        section_key=section_key,
        content=target_edit.content_before,
        expected_version=existing.version,
        user_id=user_id,
        content_before=existing.content,
        source="revert",
    )

    if result is None:
        raise HTTPException(status_code=412, detail="Version conflict during revert")

    _log_write(user_id, report_id, section_key, result.version, "section.reverted", "revert")
    return result


async def ai_rewrite_section(
    db: AsyncSession,
    report_id: int,
    section_key: str,
    instruction: str,
    user_id: int,
    llm: LLMClient,
) -> ReportSection:
    existing = await sections_repo.get_section(db, report_id, section_key)
    if existing is None:
        raise HTTPException(status_code=404, detail="Section not found")

    messages = [
        LLMMessage(role="system", content="You are a market research editor."),
        LLMMessage(
            role="user",
            content=f"{instruction}\n\n{json.dumps(existing.content)}",
        ),
    ]

    # LLMClient exception → propagates as 502 (caller maps it); zero rows written
    llm_response = await llm.call(
        operation="report.section.ai_rewrite",
        request_id=request_id_var.get(),
        messages=messages,
    )

    new_content = {"text": llm_response.content}

    result = await sections_repo.write_section_cte(
        db,
        report_id=report_id,
        section_key=section_key,
        content=new_content,
        expected_version=existing.version,
        user_id=user_id,
        content_before=existing.content,
        source="ai_rewrite",
    )

    if result is None:
        raise HTTPException(status_code=412, detail="Version conflict during AI rewrite")

    _log_write(user_id, report_id, section_key, result.version, "section.ai_rewritten", "ai_rewrite")
    return result


async def get_edit_history(
    db: AsyncSession,
    report_id: int,
    section_key: str,
    limit: int,
    cursor: str | None,
) -> tuple[list[ReportSectionEdit], str | None]:
    return await sections_repo.list_edits(db, report_id, section_key, limit, cursor)


def _log_write(
    user_id: int,
    report_id: int,
    section_key: str,
    version: int,
    event: str,
    source: str,
) -> None:
    logger.info(
        event,
        extra={
            "request_id": request_id_var.get(),
            "user_id": user_id,
            "report_id": report_id,
            "section_key": section_key,
            "version": version,
            "event": event,
            "source": source,
        },
    )
