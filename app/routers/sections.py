from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import ReportAccess, get_db, get_report_access
from app.llm_client import InMemoryLLMClient, LLMClient
from app.schemas.sections import (
    AIRewriteRequest,
    EditHistoryResponse,
    EditResponse,
    ReportResponse,
    RevertResponse,
    SectionResponse,
    SectionUpdateRequest,
    SectionUpdateResponse,
)
from app.services import sections as sections_service

router = APIRouter()

_llm_stub = InMemoryLLMClient()


def get_llm() -> LLMClient:
    return _llm_stub


def parse_etag(value: str) -> int:
    """Parse ETag value like '"3"' → 3."""
    return int(value.strip('"'))


@router.get("/{report_id}", response_model=ReportResponse)
async def get_report(
    report_id: int,
    access: ReportAccess = Depends(get_report_access),
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    sections = await sections_service.get_report_sections(db, report_id)
    return ReportResponse(
        report_id=report_id,
        sections=[SectionResponse.model_validate(s) for s in sections],
    )


@router.get("/{report_id}/sections/{section_key}", response_model=SectionResponse)
async def get_section(
    report_id: int,
    section_key: str,
    access: ReportAccess = Depends(get_report_access),
    db: AsyncSession = Depends(get_db),
) -> Response:
    section = await sections_service.get_section(db, report_id, section_key)
    body = SectionResponse.model_validate(section)
    return Response(
        content=body.model_dump_json(),
        media_type="application/json",
        headers={"ETag": f'"{section.version}"'},
    )


@router.patch("/{report_id}/sections/{section_key}", response_model=SectionUpdateResponse)
async def patch_section(
    report_id: int,
    section_key: str,
    body: SectionUpdateRequest,
    if_match: Annotated[str | None, Header()] = None,
    access: ReportAccess = Depends(get_report_access),
    db: AsyncSession = Depends(get_db),
) -> Response:
    if if_match is None:
        raise HTTPException(status_code=400, detail="If-Match header required")
    if not (access.is_owner or access.is_editor):
        raise HTTPException(status_code=403, detail="Write access required")

    version = parse_etag(if_match)
    result = await sections_service.update_section(
        db, report_id, section_key, body.content, version, access.user_id
    )
    if result is None:
        raise HTTPException(status_code=412, detail="Version conflict")

    await db.commit()
    resp_body = SectionUpdateResponse.model_validate(result)
    return Response(
        content=resp_body.model_dump_json(),
        media_type="application/json",
        headers={"ETag": f'"{result.version}"'},
    )


@router.get("/{report_id}/sections/{section_key}/history", response_model=EditHistoryResponse)
async def get_history(
    report_id: int,
    section_key: str,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
    access: ReportAccess = Depends(get_report_access),
    db: AsyncSession = Depends(get_db),
) -> EditHistoryResponse:
    edits, next_cursor = await sections_service.get_edit_history(db, report_id, section_key, limit, cursor)
    return EditHistoryResponse(
        edits=[EditResponse.model_validate(e) for e in edits],
        next_cursor=next_cursor,
    )


@router.post("/{report_id}/sections/{section_key}/revert/{edit_id}", response_model=RevertResponse)
async def revert_section(
    report_id: int,
    section_key: str,
    edit_id: int,
    access: ReportAccess = Depends(get_report_access),
    db: AsyncSession = Depends(get_db),
) -> RevertResponse:
    if not (access.is_owner or access.is_editor):
        raise HTTPException(status_code=403, detail="Write access required")

    result = await sections_service.revert_section(db, report_id, section_key, edit_id, access.user_id)
    await db.commit()
    return RevertResponse(version=result.version, content=result.content)


@router.post("/{report_id}/sections/{section_key}/ai-rewrite", response_model=RevertResponse)
async def ai_rewrite_section(
    report_id: int,
    section_key: str,
    body: AIRewriteRequest,
    access: ReportAccess = Depends(get_report_access),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm),
) -> RevertResponse:
    if not (access.is_owner or access.is_editor):
        raise HTTPException(status_code=403, detail="Write access required")

    try:
        result = await sections_service.ai_rewrite_section(
            db, report_id, section_key, body.instruction, access.user_id, llm
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="LLM service unavailable")

    await db.commit()
    return RevertResponse(version=result.version, content=result.content)
