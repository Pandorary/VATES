"""集成测试：health 端点 HTTP 全链路 + 路由注册 + 并发安全。

与 test_health_endpoint.py（单元测试，直接 await health_check()）的区别：
- 单测验证 health_check 协程返回值契约（字段/格式/时间准确性）
- 集成测试验证跨模块协作：
  1. FastAPI 路由注册：/api/health 路径可被 HTTP 请求匹配（路由层 <-> 视图函数）
  2. HTTP 响应序列化：返回字典经 JSON 编码后字段不丢失、类型不变（视图函数 <-> 响应序列化层）
  3. HTTP 状态码与 Content-Type 头（ASGI 协议层）
  4. 并发安全：多请求并发时均返回合法 timestamp（边界验证项）
  5. 真实 app.main 中 health 路由已注册（路由注册模块静态契约）

使用 httpx.AsyncClient + ASGITransport，不触发 app lifespan（不连 DB、不启 scheduler）。
"""
import asyncio
import re

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.main import app as real_app, health_check


_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def _parse_ts(ts: str):
    from datetime import datetime
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


@pytest.fixture
def health_app():
    """构建最小 FastAPI app，仅挂载 health 路由，避免全量路由 import 副作用"""
    app = FastAPI()
    app.add_api_route("/api/health", health_check, methods=["GET"], tags=["system"])
    return app


class TestHealthHttpIntegration:
    """HTTP 全链路：路由匹配 -> 视图函数 -> 响应序列化"""

    @pytest.mark.asyncio
    async def test_get_returns_200(self, health_app):
        """GET /api/health 应返回 200"""
        transport = ASGITransport(app=health_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/health")
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_content_type_is_json(self, health_app):
        """响应 Content-Type 应为 application/json"""
        transport = ASGITransport(app=health_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/health")
        assert "application/json" in resp.headers.get("content-type", "")

    @pytest.mark.asyncio
    async def test_response_has_all_fields_through_http(self, health_app):
        """HTTP 响应 JSON 应包含 status/app/version/timestamp 四字段（序列化不丢字段）"""
        transport = ASGITransport(app=health_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/health")
        body = resp.json()
        assert set(body.keys()) == {"status", "app", "version", "timestamp"}

    @pytest.mark.asyncio
    async def test_status_ok_through_http(self, health_app):
        """HTTP 响应 status 字段仍为 'ok'（回归）"""
        transport = ASGITransport(app=health_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/health")
        assert resp.json()["status"] == "ok"

    @pytest.mark.asyncio
    async def test_timestamp_valid_through_http(self, health_app):
        """HTTP 响应 timestamp 经 JSON 序列化后仍匹配 ISO 8601 且可解析"""
        transport = ASGITransport(app=health_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/health")
        ts = resp.json()["timestamp"]
        assert _TIMESTAMP_RE.match(ts), f"timestamp 格式不合法: {ts}"
        _parse_ts(ts)  # 不抛异常即可

    @pytest.mark.asyncio
    async def test_timestamp_current_through_http(self, health_app):
        """HTTP 响应 timestamp 应接近当前 UTC 时间（边界验证：时间准确性 < 5s）"""
        from datetime import datetime, timezone
        before = datetime.now(timezone.utc)
        transport = ASGITransport(app=health_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/health")
        after = datetime.now(timezone.utc)
        parsed = _parse_ts(resp.json()["timestamp"])
        assert abs((parsed - before).total_seconds()) < 5
        assert abs((after - parsed).total_seconds()) < 5


class TestHealthConcurrencyIntegration:
    """并发安全：端点无状态，并发请求均返回合法 timestamp（边界验证项）"""

    @pytest.mark.asyncio
    async def test_concurrent_requests_all_valid(self, health_app):
        """10 个并发请求均返回 200 + 合法 timestamp"""
        transport = ASGITransport(app=health_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            tasks = [client.get("/api/health") for _ in range(10)]
            responses = await asyncio.gather(*tasks)

        assert len(responses) == 10
        for r in responses:
            assert r.status_code == 200
            ts = r.json()["timestamp"]
            assert _TIMESTAMP_RE.match(ts), f"并发响应 timestamp 不合法: {ts}"
            _parse_ts(ts)

    @pytest.mark.asyncio
    async def test_concurrent_timestamps_all_utc(self, health_app):
        """并发请求的 timestamp 解析后均为 UTC 时区"""
        transport = ASGITransport(app=health_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            tasks = [client.get("/api/health") for _ in range(5)]
            responses = await asyncio.gather(*tasks)
        for r in responses:
            parsed = _parse_ts(r.json()["timestamp"])
            assert parsed.utcoffset().total_seconds() == 0, "并发响应 timestamp 非 UTC"


class TestHealthRouteRegistrationIntegration:
    """路由注册模块静态契约：真实 app.main 中 /api/health 已注册"""

    def test_real_app_has_health_route(self):
        """真实 app 应包含 /api/health 路由"""
        routes = {getattr(r, "path", None) for r in real_app.routes}
        assert "/api/health" in routes, "app.main 未注册 /api/health 路由"

    def test_real_app_health_route_is_get(self):
        """/api/health 路由应支持 GET 方法"""
        for r in real_app.routes:
            if getattr(r, "path", None) == "/api/health":
                methods = set(getattr(r, "methods", set()) or set())
                assert "GET" in methods, f"/api/health 不支持 GET: {methods}"
                return
        pytest.fail("/api/health 路由未找到")

    def test_health_check_is_async_function(self):
        """health_check 应为 async 函数（确保集成测试 await 调用正确）"""
        import inspect
        assert inspect.iscoroutinefunction(health_check), "health_check 不是 async 函数"
