import pytest


@pytest.mark.asyncio
async def test_revert_creates_new_edit_row(client, owner_token):
    # Patch to version 2
    await client.patch(
        "/reports/1/sections/key_trends",
        json={"content": {"items": ["new trend"]}},
        headers={"Authorization": f"Bearer {owner_token}", "If-Match": '"1"'},
    )

    # Get edit id from history
    hist = await client.get(
        "/reports/1/sections/key_trends/history",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    edit_id = hist.json()["edits"][0]["id"]

    # Revert
    resp = await client.post(
        f"/reports/1/sections/key_trends/revert/{edit_id}",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["version"] == 3  # original was 1, patched to 2, reverted to 3

    # Original edit row must still exist
    hist2 = await client.get(
        "/reports/1/sections/key_trends/history",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    ids = [e["id"] for e in hist2.json()["edits"]]
    assert edit_id in ids


@pytest.mark.asyncio
async def test_revert_wrong_section_409(client, owner_token):
    # Patch executive_summary
    await client.patch(
        "/reports/1/sections/executive_summary",
        json={"content": {"text": "changed"}},
        headers={"Authorization": f"Bearer {owner_token}", "If-Match": '"1"'},
    )
    hist = await client.get(
        "/reports/1/sections/executive_summary/history",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    edit_id = hist.json()["edits"][0]["id"]

    # Try to revert from market_size using an edit that belongs to executive_summary
    resp = await client.post(
        f"/reports/1/sections/market_size/revert/{edit_id}",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_revert_nonexistent_edit_404(client, owner_token):
    resp = await client.post(
        "/reports/1/sections/executive_summary/revert/99999",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 404
