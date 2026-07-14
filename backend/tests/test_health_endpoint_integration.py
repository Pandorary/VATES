"""集成测试：/api/health 端点增强 - HTTP 全链路 + 真实 DB + 跨模块协作验证。

本测试补充 test_health_endpoint.py（单测，使用 mock）未覆盖的集成场景：
1. HTTP 全链路：通过 ASGITransport 请求真实 FastAPI app，验证路由匹配 -> 响应序列化 -> JSON 结构
2. 真实 DB 连接：使用内存 SQLite engine，验证 check_db_connection 与真实数据库交互
3. uptime 单调递增：多次请求验证 uptime_seconds 递增
4. DB 不可用场景：真实 engine 连接失败时 db_status="disconnected"，HTTP 仍 200
5. 回归验证：原有字段保留 + 其他路由仍注册未受影响
6. _format_uptime 超大秒数边界（天级/年级）

与 test_health_endpoint.py 的区别：
- 单测使用 MagicMock 模拟 engine/db，仅验证函数行为
- 集成测试通过真实 HTTP 请求 + 真实 SQLite engine，验证 ASGI 路由匹配、JSON 序列化、真实 DB 交互
"""
import asyncio
import os
import tempfile
import time

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine

from app.main import app, _format_uptime
from config import settings


# --------------------------------------------------------------------------
# 测试夹具
# --------------------------------------------------------------------------

@pytest_asyncio.fixture
async def memory_engine():
    """创建内存 SQLite engine，用于真实 DB 连接测试（无需建表，SELECT 1 即可）"""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def broken_engine():
    """创建指向不存在目录的 engine，真实连接会失败"""
    invalid_dir = os.path.join(tempfile.gettempdir(), "nonexistent_health_test_dir_xyz_999")
    invalid_path = os.path.join(invalid_dir, "test.db")
    engine = create_async_engine(f"sqlite+aiosqlite:///{invalid_path}", echo=False)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def client():
    """构建 httpx AsyncClient，通过 ASGITransport 请求真实 app（不触发 lifespan）"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


# --------------------------------------------------------------------------
# 一、HTTP 全链路：GET /api/health 返回结构与字段
# --------------------------------------------------------------------------

class TestHealthHttpIntegration:
    """通过真实 HTTP 请求验证 health 端点完整响应结构"""

    @pytest.mark.asyncio
    async def test_http_200_with_all_fields(self, client, memory_engine):
        """HTTP 请求返回 200，响应包含原有字段 + 新增字段"""
        with patch_engine(memory_engine):
            resp = await client.get("/api/health")
        assert resp.status_code == 200
        body = resp.json()
        # 原有字段
        assert body["status"] == "ok"
        assert body["app"] == settings.APP_NAME
        assert body["version"] == settings.APP_VERSION
        # 新增字段
        assert "uptime_seconds" in body
        assert "uptime" in body
        assert "db_status" in body

    @pytest.mark.asyncio
    async def test_real_db_returns_connected(self, client, memory_engine):
        """使用真实内存 SQLite engine（非 mock），db_status=connected"""
        with patch_engine(memory_engine):
            resp = await client.get("/api/health")
        body = resp.json()
        assert body["db_status"] == "connected"
        assert "db_error" not in body

    @pytest.mark.asyncio
    async def test_uptime_seconds_is_positive_number(self, client, memory_engine):
        """uptime_seconds 为正数"""
        with patch_engine(memory_engine):
            resp = await client.get("/api/health")
        uptime = resp.json()["uptime_seconds"]
        assert isinstance(uptime, (int, float))
        assert uptime > 0

    @pytest.mark.asyncio
    async def test_uptime_seconds_rounded_two_decimals(self, client, memory_engine):
        """uptime_seconds 经 JSON 序列化后仍为两位小数"""
        with patch_engine(memory_engine):
            resp = await client.get("/api/health")
        uptime = resp.json()["uptime_seconds"]
        assert uptime == round(uptime, 2)

    @pytest.mark.asyncio
    async def test_uptime_string_nonempty_endswith_s(self, client, memory_engine):
        """uptime 为非空字符串且以 's' 结尾"""
        with patch_engine(memory_engine):
            resp = await client.get("/api/health")
        uptime = resp.json()["uptime"]
        assert isinstance(uptime, str)
        assert len(uptime) > 0
        assert uptime.endswith("s")
        assert any(c.isdigit() for c in uptime)

    @pytest.mark.asyncio
    async def test_uptime_string_consistent_with_seconds(self, client, memory_engine):
        """uptime 字符串与 _format_uptime(uptime_seconds) 一致"""
        with patch_engine(memory_engine):
            resp = await client.get("/api/health")
        body = resp.json()
        assert body["uptime"] == _format_uptime(body["uptime_seconds"])


# --------------------------------------------------------------------------
# 二、uptime 单调递增
# --------------------------------------------------------------------------

class TestUptimeMonotonicIncrease:
    """多次请求验证 uptime_seconds 单调递增"""

    @pytest.mark.asyncio
    async def test_uptime_increases_across_requests(self, client, memory_engine):
        """三次请求，uptime_seconds 应严格递增"""
        with patch_engine(memory_engine):
            resp1 = await client.get("/api/health")
            await asyncio.sleep(0.05)
            resp2 = await client.get("/api/health")
            await asyncio.sleep(0.05)
            resp3 = await client.get("/api/health")
        t1 = resp1.json()["uptime_seconds"]
        t2 = resp2.json()["uptime_seconds"]
        t3 = resp3.json()["uptime_seconds"]
        assert t2 > t1, f"第二次 uptime({t2}) 应大于第一次({t1})"
        assert t3 > t2, f"第三次 uptime({t3}) 应大于第二次({t2})"

    @pytest.mark.asyncio
    async def test_uptime_string_changes_over_time(self, client, memory_engine):
        """uptime 字符串随时间变化（至少秒数部分会变）"""
        with patch_engine(memory_engine):
            resp1 = await client.get("/api/health")
            await asyncio.sleep(1.1)  # 等待 1 秒+ 确保秒数变化
            resp2 = await client.get("/api/health")
        assert resp1.json()["uptime"] != resp2.json()["uptime"], (
            "间隔 1 秒后 uptime 字符串应变化"
        )


# --------------------------------------------------------------------------
# 三、DB 不可用场景（真实 engine 连接失败）
# --------------------------------------------------------------------------

class TestDbDisconnectedHttpIntegration:
    """DB 连接失败时 HTTP 仍 200，db_status=disconnected"""

    @pytest.mark.asyncio
    async def test_disconnected_returns_http_200(self, client, broken_engine):
        """真实 engine 连接失败 -> HTTP 200，db_status=disconnected"""
        with patch_engine(broken_engine):
            resp = await client.get("/api/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["db_status"] == "disconnected"
        assert body["status"] == "ok"

    @pytest.mark.asyncio
    async def test_disconnected_includes_db_error(self, client, broken_engine):
        """DB 不可用时响应包含 db_error 字段"""
        with patch_engine(broken_engine):
            resp = await client.get("/api/health")
        body = resp.json()
        assert "db_error" in body
        assert isinstance(body["db_error"], str)
        assert len(body["db_error"]) > 0

    @pytest.mark.asyncio
    async def test_disconnected_preserves_other_fields(self, client, broken_engine):
        """DB 不可用时原有字段和 uptime 仍正常返回"""
        with patch_engine(broken_engine):
            resp = await client.get("/api/health")
        body = resp.json()
        assert body["status"] == "ok"
        assert body["app"] == settings.APP_NAME
        assert body["version"] == settings.APP_VERSION
        assert body["uptime_seconds"] > 0
        assert isinstance(body["uptime"], str)
        assert body["uptime"].endswith("s")
        assert body["db_status"] == "disconnected"

    @pytest.mark.asyncio
    async def test_disconnected_then_connected_recovery(self, client, broken_engine, memory_engine):
        """DB 恢复后 db_status 从 disconnected 变为 connected"""
        with patch_engine(broken_engine):
            resp1 = await client.get("/api/health")
        assert resp1.json()["db_status"] == "disconnected"

        with patch_engine(memory_engine):
            resp2 = await client.get("/api/health")
        assert resp2.json()["db_status"] == "connected"


# --------------------------------------------------------------------------
# 四、回归验证：原有字段 + 其他路由未受影响
# --------------------------------------------------------------------------

class TestRegressionIntegration:
    """回归验证：health 改动不影响原有字段和其他路由"""

    @pytest.mark.asyncio
    async def test_original_fields_values_correct(self, client, memory_engine):
        """原有 status/app/version 字段值与配置一致"""
        with patch_engine(memory_engine):
            resp = await client.get("/api/health")
        body = resp.json()
        assert body["status"] == "ok"
        assert body["app"] == settings.APP_NAME
        assert body["version"] == settings.APP_VERSION

    def test_other_routes_still_registered(self):
        """其他业务路由仍注册在 app 上，未因 health 改动丢失

        使用 OpenAPI schema 获取所有注册路径（FastAPI 新版 include_router
        生成 _IncludedRouter 包装对象，不直接暴露 path 属性）。
        """
        paths = set(app.openapi()["paths"].keys())
        # health 路由
        assert "/api/health" in paths
        # 其他业务路由仍存在
        assert any("/api/v1/holdings" in p for p in paths), "holdings 路由应仍注册"
        assert any("/api/v1/prediction" in p for p in paths), "prediction 路由应仍注册"
        assert any("/api/v1/chat" in p for p in paths), "chat 路由应仍注册"
        assert any("/api/v1/search" in p for p in paths), "search 路由应仍注册"

    @pytest.mark.asyncio
    async def test_other_routes_not_affected_by_health_change(self, client, memory_engine):
        """health 改动不影响其他路由的注册和匹配

        通过 OpenAPI schema 验证业务路由数量 > 1（不只 health），
        证明 include_router 未受影响。
        """
        paths = set(app.openapi()["paths"].keys())
        business_paths = {p for p in paths if p.startswith("/api/v1/")}
        assert len(business_paths) > 5, (
            f"业务路由应 >5 个，实际 {len(business_paths)}：{business_paths}"
        )

    @pytest.mark.asyncio
    async def test_health_path_unchanged(self, client, memory_engine):
        """health 端点路径仍为 /api/health，未变"""
        with patch_engine(memory_engine):
            resp = await client.get("/api/health")
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_health_response_backward_compatible(self, client, memory_engine):
        """新增字段不破坏原有响应结构（原有字段仍在、类型不变）"""
        with patch_engine(memory_engine):
            resp = await client.get("/api/health")
        body = resp.json()
        # 原有三个字段类型不变
        assert isinstance(body["status"], str)
        assert isinstance(body["app"], str)
        assert isinstance(body["version"], str)


# --------------------------------------------------------------------------
# 五、_format_uptime 边界验证（集成级别补充）
# --------------------------------------------------------------------------

class TestFormatUptimeBoundaryIntegration:
    """_format_uptime 超大秒数边界验证"""

    def test_one_day(self):
        """1 天 = 86400 秒"""
        result = _format_uptime(86400)
        assert "1d" in result
        assert result.endswith("s")

    def test_one_year(self):
        """365 天 = 86400*365 秒，不崩溃"""
        result = _format_uptime(86400 * 365)
        assert "d" in result
        assert result.endswith("s")
        assert "365d" in result

    def test_multi_day_with_hours(self):
        """多天 + 小时"""
        result = _format_uptime(86400 + 3600 + 60 + 1)
        assert "1d" in result
        assert "1h" in result
        assert "1m" in result
        assert result.endswith("1s")

    def test_near_zero(self):
        """接近 0 秒（0.001s）-> '0s'"""
        assert _format_uptime(0.001) == "0s"

    def test_just_under_one_second(self):
        """0.9 秒截断为 0s"""
        assert _format_uptime(0.9) == "0s"

    def test_extremely_large_value(self):
        """极大值（10 年）不崩溃"""
        result = _format_uptime(86400 * 365 * 10)
        assert isinstance(result, str)
        assert result.endswith("s")
        assert "d" in result


# --------------------------------------------------------------------------
# 六、服务刚启动（<1 秒）边界场景
# --------------------------------------------------------------------------

class TestJustStartedBoundary:
    """模拟服务刚启动：patch _START_TIME 为当前 monotonic 时间，uptime 接近 0"""

    @pytest.mark.asyncio
    async def test_uptime_near_zero_when_just_started(self, client, memory_engine):
        """刚启动时 uptime_seconds 接近 0，uptime 显示 '0s'"""
        with patch_engine(memory_engine), _patch("app.main._START_TIME", time.monotonic()):
            resp = await client.get("/api/health")
        body = resp.json()
        assert body["uptime_seconds"] >= 0
        assert body["uptime_seconds"] < 1, (
            f"刚启动 uptime_seconds 应 <1，实际 {body['uptime_seconds']}"
        )
        assert body["uptime"] == "0s", (
            f"刚启动 uptime 应为 '0s'，实际 '{body['uptime']}'"
        )

    @pytest.mark.asyncio
    async def test_just_started_other_fields_normal(self, client, memory_engine):
        """刚启动时其他字段仍正常返回"""
        with patch_engine(memory_engine), _patch("app.main._START_TIME", time.monotonic()):
            resp = await client.get("/api/health")
        body = resp.json()
        assert resp.status_code == 200
        assert body["status"] == "ok"
        assert body["app"] == settings.APP_NAME
        assert body["version"] == settings.APP_VERSION
        assert body["db_status"] == "connected"


# --------------------------------------------------------------------------
# 辅助函数
# --------------------------------------------------------------------------

from unittest.mock import patch as _patch


def patch_engine(engine):
    """返回 patch 上下文，替换 app.main.engine 为测试 engine"""
    return _patch("app.main.engine", engine)
