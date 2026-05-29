import pytest


@pytest.mark.asyncio
async def test_no_token_returns_401(client):
    resp = await client.get("/reports/1")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_invalid_token_returns_401(client):
    resp = await client.get("/reports/1", headers={"Authorization": "Bearer notavalidtoken"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_owner_token_on_own_report_returns_200(client, owner_token):
    resp = await client.get("/reports/1", headers={"Authorization": f"Bearer {owner_token}"})
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_no_access_token_returns_403(client, no_access_token):
    resp = await client.get("/reports/1", headers={"Authorization": f"Bearer {no_access_token}"})
    assert resp.status_code == 403
