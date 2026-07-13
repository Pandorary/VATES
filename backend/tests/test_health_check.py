"""
health_check 单元测试
验证 /api/health 端点返回的 dict 包含 hostname 字段且类型正确。

直接调用 health_check() 函数（通过 asyncio.run），
避免使用 TestClient 触发 FastAPI lifespan（会初始化 DB、行情管理器等）。
"""
import asyncio
import socket

from app.main import health_check


class TestHealthCheck:
    """测试 health_check 函数返回值"""

    def test_hostname_field_exists(self):
        """hostname 字段应存在于返回 dict 中"""
        result = asyncio.run(health_check())
        assert "hostname" in result, "返回 dict 缺少 hostname 字段"

    def test_hostname_is_string(self):
        """hostname 值应为字符串类型"""
        result = asyncio.run(health_check())
        assert isinstance(result["hostname"], str), (
            f"hostname 应为 str 类型，实际为 {type(result['hostname']).__name__}"
        )

    def test_hostname_matches_socket(self):
        """hostname 应与 socket.gethostname() 一致"""
        result = asyncio.run(health_check())
        assert result["hostname"] == socket.gethostname(), (
            f"hostname={result['hostname']!r} 与 socket.gethostname()={socket.gethostname()!r} 不一致"
        )

    def test_existing_fields_preserved(self):
        """原有 status/app/version 字段应保留"""
        result = asyncio.run(health_check())
        assert "status" in result, "缺少 status 字段"
        assert "app" in result, "缺少 app 字段"
        assert "version" in result, "缺少 version 字段"
