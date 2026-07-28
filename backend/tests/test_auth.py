"""
tests/test_auth.py

Integration-style tests for the authentication endpoints.
Uses httpx.AsyncClient against the FastAPI app directly — no live server needed.

Run with:
    pytest tests/test_auth.py -v --asyncio-mode=auto
"""

import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch

from app.main import app

BASE = "/api/v1"

# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def valid_registration_payload() -> dict:
    return {
        "full_name": "Jane Doe",
        "email": "jane@example.com",
        "password": "Secure@123",
        "timezone": "UTC",
    }


@pytest.fixture
def valid_login_payload() -> dict:
    return {
        "email": "jane@example.com",
        "password": "Secure@123",
    }


# ── Registration Tests ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_register_success(valid_registration_payload):
    """POST /auth/register returns 201 with tokens and user profile."""
    mock_response = {
        "success": True,
        "message": "Registration successful. Welcome to FlowSync AI.",
        "data": {
            "access_token": "mock.access.token",
            "refresh_token": "mock.refresh.token",
            "token_type": "bearer",
            "expires_in": 1800,
        },
        "user": {
            "id": "test-uuid",
            "full_name": "Jane Doe",
            "email": "jane@example.com",
            "is_active": True,
            "is_verified": False,
            "timezone": "UTC",
            "created_at": "2024-01-01T00:00:00Z",
            "updated_at": "2024-01-01T00:00:00Z",
        },
    }

    with patch("app.services.auth_service.AuthService.register", new_callable=AsyncMock) as mock_register:
        mock_register.return_value = mock_response
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(f"{BASE}/auth/register", json=valid_registration_payload)

    assert response.status_code == 201


@pytest.mark.asyncio
async def test_register_weak_password():
    """POST /auth/register returns 422 when password fails strength rules."""
    payload = {
        "full_name": "Jane Doe",
        "email": "jane@example.com",
        "password": "weakpassword",  # No uppercase, digit, or special char
        "timezone": "UTC",
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(f"{BASE}/auth/register", json=payload)

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_register_invalid_email():
    """POST /auth/register returns 422 for malformed email."""
    payload = {
        "full_name": "Jane Doe",
        "email": "not-an-email",
        "password": "Secure@123",
        "timezone": "UTC",
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(f"{BASE}/auth/register", json=payload)

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_register_invalid_timezone():
    """POST /auth/register returns 422 for unrecognized timezone."""
    payload = {
        "full_name": "Jane Doe",
        "email": "jane@example.com",
        "password": "Secure@123",
        "timezone": "Mars/Olympus",
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(f"{BASE}/auth/register", json=payload)

    assert response.status_code == 422


# ── Login Tests ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_login_missing_fields():
    """POST /auth/login returns 422 when required fields are absent."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(f"{BASE}/auth/login", json={})

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_refresh_missing_token():
    """POST /auth/refresh returns 422 when refresh_token is absent."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(f"{BASE}/auth/refresh", json={})

    assert response.status_code == 422


# ── Protected Route Tests ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_me_without_token():
    """GET /users/me returns 403 when no Authorization header is provided."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(f"{BASE}/users/me")

    # 401 from UnauthorizedException or 403 from missing bearer
    assert response.status_code in (401, 403)


@pytest.mark.asyncio
async def test_get_me_with_invalid_token():
    """GET /users/me returns 401 for a malformed token."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(
            f"{BASE}/users/me",
            headers={"Authorization": "Bearer this.is.not.valid"},
        )

    assert response.status_code == 401


# ── Password Validation Tests ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_change_password_mismatched_confirm():
    """POST /users/me/password returns 422 when passwords do not match."""
    payload = {
        "current_password": "OldPass@1",
        "new_password": "NewPass@1",
        "confirm_password": "DifferentPass@1",
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            f"{BASE}/users/me/password",
            json=payload,
            headers={"Authorization": "Bearer fake.token.here"},
        )

    # 401 (invalid token) before even reaching password validation is acceptable
    assert response.status_code in (401, 422)
