import pytest


@pytest.mark.asyncio
async def test_create_share_201(client, owner_token):
    resp = await client.post(
        "/reports/1/shares",
        json={"target_user_id": 2, "permission": "view"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["target_user_id"] == 2
    assert data["permission"] == "view"
    assert data["report_id"] == 1


@pytest.mark.asyncio
async def test_create_share_cross_org_403(client, owner_token):
    resp = await client.post(
        "/reports/1/shares",
        json={"target_user_id": 4, "permission": "view"},  # user 4 is org 2
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_create_share_duplicate_409(client, owner_token):
    await client.post(
        "/reports/1/shares",
        json={"target_user_id": 3, "permission": "view"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    resp = await client.post(
        "/reports/1/shares",
        json={"target_user_id": 3, "permission": "edit"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_create_share_non_owner_403(client, no_access_token):
    resp = await client.post(
        "/reports/1/shares",
        json={"target_user_id": 3, "permission": "view"},
        headers={"Authorization": f"Bearer {no_access_token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_revoke_share_204(client, owner_token):
    create_resp = await client.post(
        "/reports/1/shares",
        json={"target_user_id": 2, "permission": "view"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    share_id = create_resp.json()["id"]
    resp = await client.delete(f"/reports/1/shares/{share_id}", headers={"Authorization": f"Bearer {owner_token}"})
    assert resp.status_code == 204


@pytest.mark.asyncio
async def test_revoke_share_idempotent_204(client, owner_token):
    create_resp = await client.post(
        "/reports/1/shares",
        json={"target_user_id": 2, "permission": "view"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    share_id = create_resp.json()["id"]
    await client.delete(f"/reports/1/shares/{share_id}", headers={"Authorization": f"Bearer {owner_token}"})
    resp = await client.delete(f"/reports/1/shares/{share_id}", headers={"Authorization": f"Bearer {owner_token}"})
    assert resp.status_code == 204


@pytest.mark.asyncio
async def test_list_shares_owner_only(client, owner_token):
    await client.post(
        "/reports/1/shares",
        json={"target_user_id": 2, "permission": "view"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    resp = await client.get("/reports/1/shares", headers={"Authorization": f"Bearer {owner_token}"})
    assert resp.status_code == 200
    assert isinstance(resp.json()["shares"], list)
    assert len(resp.json()["shares"]) >= 1


@pytest.mark.asyncio
async def test_list_shares_excludes_revoked(client, owner_token):
    create_resp = await client.post(
        "/reports/1/shares",
        json={"target_user_id": 2, "permission": "view"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    share_id = create_resp.json()["id"]
    await client.delete(f"/reports/1/shares/{share_id}", headers={"Authorization": f"Bearer {owner_token}"})
    resp = await client.get("/reports/1/shares", headers={"Authorization": f"Bearer {owner_token}"})
    ids = [s["id"] for s in resp.json()["shares"]]
    assert share_id not in ids
