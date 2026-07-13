"""集成测试：GET /api/health 端点 HTTP 全链路验证。

使用 httpx.AsyncClient + ASGITransport(app=app) 直接测试主应用，
无需 memory_db 夹具（health 端点不访问数据库），
ASGITransport 不触发 lifespan，不会启动调度器。

验证项：
1. HTTP 200 状态码
2. 响应体同时包含 status / app / version 三字段
3. status 值为 "ok"
4. version 匹配 semver 格式
5. Content-Type 含 application/json
"""
import re

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app

# semver 正则：MAJOR.MINOR.PATCH + 可选 pre-release + 可选 build metadata
# 与 test_health.py 保持一致
SEMVER_PATTERN = re.compile(
    r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z-]+)?(?:\+[0-9A-Za-z-]+)?$"
)


class TestHealthEndpointIntegration:
    """GET /api/health 端点 HTTP 全链路集成测试"""

    @pytest.mark.asyncio
    async def test_health_returns_200(self):
        """健康检查端点应返回 HTTP 200"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/health")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_health_response_has_required_fields(self):
        """响应体应同时包含 status / app / version 三个字段"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/health")
        data = response.json()
        assert set(data.keys()) == {"status", "app", "version"}, (
            f"键集合应为 {{status, app, version}}，实际为 {set(data.keys())}"
        )

    @pytest.mark.asyncio
    async def test_health_status_value_is_ok(self):
        """status 字段值应为 'ok'"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/health")
        data = response.json()
        assert data["status"] == "ok"

    @pytest.mark.asyncio
    async def test_health_version_is_semver(self):
        """version 字段应匹配 semver 格式"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/health")
        data = response.json()
        assert SEMVER_PATTERN.match(data["version"]) is not None, (
            f"version '{data['version']}' 不是合法 semver"
        )

    @pytest.mark.asyncio
    async def test_health_content_type_is_json(self):
        """响应头 Content-Type 应含 application/json"""
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/health")
        assert "application/json" in response.headers["content-type"], (
            f"Content-Type 应含 application/json，实际为 {response.headers['content-type']}"
        )
