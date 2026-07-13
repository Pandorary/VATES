"""集成测试：health_check 端点 HTTP 全链路 + 路由注册 + 字段完整性验证。

单元测试（test_health_check.py）直接调用 health_check() 函数验证返回 dict；
本集成测试通过 httpx.AsyncClient + ASGITransport 走完整 HTTP 链路：
FastAPI 路由匹配 -> 请求处理 -> JSON 序列化 -> 响应。

同时验证：
1. /api/health 路由已在主 app 上正确注册（路径、methods、tag）
2. HTTP 响应包含 hostname 字段且类型/值正确
3. 原有 status/app/version 字段在 HTTP 响应中保留（防回归）
4. hostname 在进程生命周期内多次调用结果一致（稳定性边界验证）
5. 响应 Content-Type 为 application/json

构建独立 FastAPI app 注册 health_check，避免触发主 app 的 lifespan
（lifespan 会初始化 DB、行情管理器、定时任务，在测试环境中不可用）。
"""
import socket

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.main import app as main_app, health_check


@pytest_asyncio.fixture
async def health_client():
    """构建独立 FastAPI app + httpx AsyncClient，仅注册 health_check 路由。

    避免使用主 app（会触发 lifespan 初始化 DB/行情/定时任务）。
    """
    app = FastAPI()
    app.add_api_route("/api/health", health_check, methods=["GET"], tags=["system"])

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


# --------------------------------------------------------------------------
# 一、HTTP 全链路：GET /api/health 响应完整性
# --------------------------------------------------------------------------

class TestHealthEndpointHttpFullChain:
    """通过 HTTP 请求验证 /api/health 端点全链路"""

    @pytest.mark.asyncio
    async def test_health_returns_200(self, health_client):
        """GET /api/health 应返回 200"""
        resp = await health_client.get("/api/health")
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_health_content_type_is_json(self, health_client):
        """响应 Content-Type 应为 application/json"""
        resp = await health_client.get("/api/health")
        assert "application/json" in resp.headers["content-type"], (
            f"Content-Type 非 application/json: {resp.headers['content-type']}"
        )

    @pytest.mark.asyncio
    async def test_health_response_contains_hostname(self, health_client):
        """HTTP 响应 JSON 应包含 hostname 字段"""
        resp = await health_client.get("/api/health")
        body = resp.json()
        assert "hostname" in body, "HTTP 响应缺少 hostname 字段"

    @pytest.mark.asyncio
    async def test_health_hostname_is_string(self, health_client):
        """hostname 字段应为字符串类型"""
        resp = await health_client.get("/api/health")
        body = resp.json()
        assert isinstance(body["hostname"], str), (
            f"hostname 应为 str，实际为 {type(body['hostname']).__name__}"
        )

    @pytest.mark.asyncio
    async def test_health_hostname_matches_socket(self, health_client):
        """hostname 应与 socket.gethostname() 一致（交叉验证，对应功能验证的 hostname 命令比对）"""
        resp = await health_client.get("/api/health")
        body = resp.json()
        assert body["hostname"] == socket.gethostname(), (
            f"响应 hostname={body['hostname']!r} 与 socket.gethostname()={socket.gethostname()!r} 不一致"
        )

    @pytest.mark.asyncio
    async def test_health_all_fields_present(self, health_client):
        """status/app/version/hostname 四个字段都应在 HTTP 响应中（防回归）"""
        resp = await health_client.get("/api/health")
        body = resp.json()
        for field in ["status", "app", "version", "hostname"]:
            assert field in body, f"HTTP 响应缺少 {field} 字段"

    @pytest.mark.asyncio
    async def test_health_status_is_ok(self, health_client):
        """status 字段值应为 'ok'（防回归）"""
        resp = await health_client.get("/api/health")
        body = resp.json()
        assert body["status"] == "ok"


# --------------------------------------------------------------------------
# 二、hostname 稳定性边界验证
# --------------------------------------------------------------------------

class TestHealthHostnameStability:
    """hostname 在进程生命周期内多次调用结果应一致"""

    @pytest.mark.asyncio
    async def test_hostname_stable_across_multiple_calls(self, health_client):
        """连续 5 次调用 /api/health，hostname 值应完全一致"""
        hostnames = []
        for _ in range(5):
            resp = await health_client.get("/api/health")
            hostnames.append(resp.json()["hostname"])
        assert len(set(hostnames)) == 1, (
            f"hostname 在多次调用中不稳定: {hostnames}"
        )

    @pytest.mark.asyncio
    async def test_hostname_consistent_with_direct_call(self, health_client):
        """HTTP 响应的 hostname 应与直接调用 health_check() 一致"""
        resp = await health_client.get("/api/health")
        http_hostname = resp.json()["hostname"]
        direct_result = await health_check()
        assert http_hostname == direct_result["hostname"], (
            f"HTTP hostname={http_hostname!r} 与直接调用={direct_result['hostname']!r} 不一致"
        )


# --------------------------------------------------------------------------
# 三、路由注册集成验证：health_check 已在主 app 上正确挂载
# --------------------------------------------------------------------------

class TestHealthRouteRegistration:
    """验证 /api/health 路由已在主 app 上正确注册"""

    def test_health_route_registered_on_main_app(self):
        """/api/health 路由应已在主 app 上注册"""
        routes = {route.path: route for route in main_app.routes if hasattr(route, "path")}
        assert "/api/health" in routes, "主 app 未注册 /api/health 路由"

    def test_health_route_methods_includes_get(self):
        """/api/health 路由应支持 GET 方法"""
        routes = {route.path: route for route in main_app.routes if hasattr(route, "path")}
        health_route = routes["/api/health"]
        assert "GET" in health_route.methods, (
            f"/api/health 不支持 GET，methods={health_route.methods}"
        )

    def test_health_route_tag_is_system(self):
        """/api/health 路由 tag 应为 system"""
        routes = {route.path: route for route in main_app.routes if hasattr(route, "path")}
        health_route = routes["/api/health"]
        tags = getattr(health_route, "tags", None) or []
        assert "system" in tags, f"/api/health tag 不是 system，实际 tags={tags}"
