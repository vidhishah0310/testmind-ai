import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_check_reports_connected(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert "X-Correlation-ID" in response.headers
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert data["app"] == "TestMind AI"


@pytest.mark.asyncio
async def test_correlation_id_is_echoed(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health", headers={"X-Correlation-ID": "trace-abc-123"})
    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "trace-abc-123"
