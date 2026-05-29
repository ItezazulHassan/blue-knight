import pytest


@pytest.mark.asyncio
async def test_get_report_200(client, owner_token):
    resp = await client.get("/reports/1", headers={"Authorization": f"Bearer {owner_token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["report_id"] == 1
    assert len(data["sections"]) == 3
    keys = {s["section_key"] for s in data["sections"]}
    assert keys == {"executive_summary", "market_size", "key_trends"}


@pytest.mark.asyncio
async def test_get_section_200_with_etag(client, owner_token):
    resp = await client.get(
        "/reports/1/sections/executive_summary",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 200
    assert "etag" in resp.headers
    assert resp.headers["etag"] == '"1"'
    data = resp.json()
    assert data["section_key"] == "executive_summary"
    assert data["version"] == 1


@pytest.mark.asyncio
async def test_get_section_404(client, owner_token):
    resp = await client.get(
        "/reports/1/sections/nonexistent_key",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_patch_section_200(client, owner_token):
    new_content = {"text": "Updated executive summary content"}
    resp = await client.patch(
        "/reports/1/sections/executive_summary",
        json={"content": new_content},
        headers={"Authorization": f"Bearer {owner_token}", "If-Match": '"1"'},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["version"] == 2
    assert data["content"] == new_content
    assert resp.headers["etag"] == '"2"'


@pytest.mark.asyncio
async def test_patch_section_missing_if_match_400(client, owner_token):
    resp = await client.patch(
        "/reports/1/sections/executive_summary",
        json={"content": {"text": "new"}},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_patch_section_stale_version_412(client, owner_token):
    resp = await client.patch(
        "/reports/1/sections/executive_summary",
        json={"content": {"text": "new"}},
        headers={"Authorization": f"Bearer {owner_token}", "If-Match": '"999"'},
    )
    assert resp.status_code == 412


@pytest.mark.asyncio
async def test_patch_section_viewer_403(client, owner_token, no_access_token):
    from tests.conftest import make_token
    # Share with viewer
    await client.post(
        "/reports/1/shares",
        json={"target_user_id": 2, "permission": "view"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    viewer_token = make_token(user_id=2, org_id=1)
    resp = await client.patch(
        "/reports/1/sections/executive_summary",
        json={"content": {"text": "new"}},
        headers={"Authorization": f"Bearer {viewer_token}", "If-Match": '"1"'},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_get_history_200(client, owner_token):
    # Make an edit first
    await client.patch(
        "/reports/1/sections/market_size",
        json={"content": {"value": "$5B"}},
        headers={"Authorization": f"Bearer {owner_token}", "If-Match": '"1"'},
    )
    resp = await client.get(
        "/reports/1/sections/market_size/history",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "edits" in data
    assert len(data["edits"]) >= 1
    assert data["edits"][0]["version_after"] == 2
