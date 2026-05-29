import pytest

from app.llm_client import InMemoryLLMClient
from app.routers.sections import get_llm


@pytest.mark.asyncio
async def test_ai_rewrite_200(client, owner_token):
    resp = await client.post(
        "/reports/1/sections/executive_summary/ai-rewrite",
        json={"instruction": "make it more concise"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["version"] == 2
    assert "text" in data["content"]
    # InMemoryLLMClient uppercases the last user message
    assert data["content"]["text"] == data["content"]["text"].upper()


@pytest.mark.asyncio
async def test_ai_rewrite_llm_failure_502_no_rows_written(client, owner_token):
    stub = InMemoryLLMClient()
    stub.set_failure(ValueError("LLM down"))

    from app.main import app
    app.dependency_overrides[get_llm] = lambda: stub

    try:
        resp = await client.post(
            "/reports/1/sections/executive_summary/ai-rewrite",
            json={"instruction": "make it shorter"},
            headers={"Authorization": f"Bearer {owner_token}"},
        )
    finally:
        del app.dependency_overrides[get_llm]

    assert resp.status_code == 502

    # Section version must still be 1 (no rows written)
    check = await client.get(
        "/reports/1/sections/executive_summary",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert check.json()["version"] == 1
