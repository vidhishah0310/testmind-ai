import pytest
from httpx import AsyncClient


async def _register_and_headers(client: AsyncClient, email: str, name: str) -> dict[str, str]:
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "Password123"},
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.mark.asyncio
async def test_project_crud_and_ownership_isolation(client: AsyncClient) -> None:
    alice = await _register_and_headers(client, "alice@test.io", "Alice")
    bob = await _register_and_headers(client, "bob@test.io", "Bob")

    # Create
    create_res = await client.post(
        "/api/v1/projects",
        headers=alice,
        json={"name": "Payment Service", "description": "Core checkout logic"},
    )
    assert create_res.status_code == 201
    project = create_res.json()
    project_id = project["id"]
    assert project["name"] == "Payment Service"
    assert project["language"] == "python"
    assert project["latest_version_number"] == 0
    assert project["run_count"] == 0

    # Duplicate name for same user rejected
    dup_res = await client.post(
        "/api/v1/projects",
        headers=alice,
        json={"name": "payment service"},
    )
    assert dup_res.status_code == 409
    assert dup_res.json()["error"]["code"] == "PROJECT_NAME_CONFLICT"

    # Same name allowed for different user
    bob_create = await client.post(
        "/api/v1/projects",
        headers=bob,
        json={"name": "Payment Service"},
    )
    assert bob_create.status_code == 201

    # Cross-user access denied cleanly as 404 (no existence leak)
    assert (await client.get(f"/api/v1/projects/{project_id}", headers=bob)).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/projects/{project_id}",
            headers=bob,
            json={"name": "Hijacked"},
        )
    ).status_code == 404
    assert (await client.delete(f"/api/v1/projects/{project_id}", headers=bob)).status_code == 404

    # Search & pagination
    await client.post("/api/v1/projects", headers=alice, json={"name": "Auth Module"})
    list_res = await client.get("/api/v1/projects?search=pay&page=1&page_size=10", headers=alice)
    assert list_res.status_code == 200
    body = list_res.json()
    assert body["meta"]["total"] == 1
    assert body["items"][0]["id"] == project_id

    # Update (rename + description)
    patch_res = await client.patch(
        f"/api/v1/projects/{project_id}",
        headers=alice,
        json={"name": "Checkout Service", "description": "Updated scope"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["name"] == "Checkout Service"
    assert patch_res.json()["description"] == "Updated scope"

    # Empty patch rejected
    empty_patch = await client.patch(f"/api/v1/projects/{project_id}", headers=alice, json={})
    assert empty_patch.status_code == 400
    assert empty_patch.json()["error"]["code"] == "NO_CHANGES_PROVIDED"

    # Malformed ObjectId handled cleanly
    assert (await client.get("/api/v1/projects/not-an-id", headers=alice)).status_code == 404

    # Delete
    del_res = await client.delete(f"/api/v1/projects/{project_id}", headers=alice)
    assert del_res.status_code == 204
    assert (await client.get(f"/api/v1/projects/{project_id}", headers=alice)).status_code == 404


@pytest.mark.asyncio
async def test_projects_require_authentication(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/projects")).status_code == 401
    assert (await client.post("/api/v1/projects", json={"name": "Unauth"})).status_code == 401
