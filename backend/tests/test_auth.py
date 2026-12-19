import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_login_and_me_flow(client: AsyncClient) -> None:
    register_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "Alice@Example.com",
            "full_name": "  Alice Researcher  ",
            "password": "Password123",
        },
    )
    assert register_res.status_code == 201
    reg_body = register_res.json()
    assert reg_body["token_type"] == "bearer"
    assert reg_body["user"]["email"] == "alice@example.com"
    assert reg_body["user"]["full_name"] == "Alice Researcher"
    assert "password_hash" not in reg_body["user"]

    # Duplicate email (case-insensitive)
    dup_res = await client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "full_name": "Alice Two", "password": "Password123"},
    )
    assert dup_res.status_code == 409
    assert dup_res.json()["error"]["code"] == "EMAIL_ALREADY_EXISTS"

    # Wrong password rejected
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword1"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Valid login
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "Password123"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    # /me with valid token
    me_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "alice@example.com"

    # /me without token
    unauth = await client.get("/api/v1/auth/me")
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

    # /me with tampered token
    tampered = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert tampered.status_code == 401
    assert tampered.json()["error"]["code"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_register_weak_password_validation(client: AsyncClient) -> None:
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": "weak@example.com", "full_name": "Bob", "password": "onlyletters"},
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"
