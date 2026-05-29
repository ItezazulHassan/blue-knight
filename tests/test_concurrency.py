import asyncio
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import text

from app.main import app
from app.dependencies import get_db
from tests.conftest import TestAsyncSessionLocal, test_engine, make_token


@pytest.fixture(autouse=True)
async def reset_key_trends():
    """Reset key_trends section to version 1 before and after this test module."""
    async with test_engine.begin() as conn:
        await conn.execute(text("""
            UPDATE report_sections
            SET version = 1, content = '{"items": ["AI adoption", "Regulatory scrutiny"]}'::jsonb
            WHERE report_id = 1 AND section_key = 'key_trends'
        """))
        await conn.execute(text("""
            DELETE FROM report_section_edits
            WHERE report_id = 1 AND section_key = 'key_trends'
        """))
    yield
    # Cleanup again so other tests get a clean slate
    async with test_engine.begin() as conn:
        await conn.execute(text("""
            UPDATE report_sections
            SET version = 1, content = '{"items": ["AI adoption", "Regulatory scrutiny"]}'::jsonb
            WHERE report_id = 1 AND section_key = 'key_trends'
        """))
        await conn.execute(text("DELETE FROM report_section_edits WHERE report_id = 1 AND section_key = 'key_trends'"))


@pytest.mark.asyncio
async def test_concurrent_patches_412(setup_test_db):
    """
    Two simultaneous PATCHes with the same If-Match version:
    exactly one must succeed (200) and one must fail (412).
    """
    owner_token = make_token(user_id=1, org_id=1)
    headers = {"Authorization": f"Bearer {owner_token}", "If-Match": '"1"'}

    # Each request gets its own real-committing session
    def _real_session_factory():
        async def _override():
            async with TestAsyncSessionLocal() as session:
                yield session
        return _override

    async def make_request(content_val: str):
        app.dependency_overrides[get_db] = _real_session_factory()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            resp = await ac.patch(
                "/reports/1/sections/key_trends",
                json={"content": {"items": [content_val]}},
                headers=headers,
            )
        return resp

    results = await asyncio.gather(
        make_request("from A"),
        make_request("from B"),
        return_exceptions=True,
    )
    app.dependency_overrides.clear()

    statuses = sorted([
        r.status_code for r in results
        if not isinstance(r, Exception) and hasattr(r, "status_code")
    ])
    assert statuses == [200, 412], f"Expected [200, 412], got {statuses}"
