"""TDD 测试：验证 /api/health 端点的 uptime 和 db_status 增强

覆盖：
1. _format_uptime 格式化函数（正常值、边界值、负值、浮点）
2. check_db_connection 数据库连接检查（成功/失败）
3. health_check 端点返回字段完整性（原有字段保留 + 新增字段）
"""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from app.main import _format_uptime, check_db_connection, health_check
from config import settings


class TestFormatUptime:
    """测试 _format_uptime 格式化函数"""

    def test_zero_seconds(self):
        assert _format_uptime(0) == "0s"

    def test_less_than_minute(self):
        assert _format_uptime(45) == "45s"

    def test_exactly_one_minute(self):
        assert _format_uptime(60) == "1m 0s"

    def test_minutes_and_seconds(self):
        assert _format_uptime(125) == "2m 5s"

    def test_hours_minutes_seconds(self):
        assert _format_uptime(3725) == "1h 2m 5s"

    def test_days(self):
        assert _format_uptime(90061) == "1d 1h 1m 1s"

    def test_negative_clamped_to_zero(self):
        """monotonic 不应返回负值，但需防御性处理"""
        assert _format_uptime(-5) == "0s"

    def test_float_seconds_truncated_to_int(self):
        """小数部分被截断为整数秒"""
        assert _format_uptime(45.9) == "45s"


class TestCheckDbConnection:
    """测试 check_db_connection 数据库连接检查"""

    def test_connected(self):
        """engine.connect + SELECT 1 成功 -> ('connected', None)"""
        mock_engine = MagicMock()
        mock_conn = AsyncMock()
        mock_engine.connect.return_value = mock_conn
        mock_conn.__aenter__.return_value = mock_conn
        mock_conn.__aexit__.return_value = False

        with patch("app.main.engine", mock_engine):
            status, error = asyncio.run(check_db_connection())

        assert status == "connected"
        assert error is None
        mock_conn.execute.assert_awaited_once()

    def test_disconnected_on_exception(self):
        """engine.connect 抛异常 -> ('disconnected', 错误信息)"""
        mock_engine = MagicMock()
        mock_engine.connect.side_effect = Exception("DB unavailable")

        with patch("app.main.engine", mock_engine):
            status, error = asyncio.run(check_db_connection())

        assert status == "disconnected"
        assert error is not None
        assert "DB unavailable" in error


class TestHealthCheck:
    """测试 health_check 端点返回字段"""

    def test_returns_original_fields(self):
        """原有 status/app/version 字段必须保留"""
        with patch("app.main.check_db_connection", new=AsyncMock(return_value=("connected", None))):
            result = asyncio.run(health_check())
        assert result["status"] == "ok"
        assert result["app"] == settings.APP_NAME
        assert result["version"] == settings.APP_VERSION

    def test_returns_uptime_seconds_positive(self):
        with patch("app.main.check_db_connection", new=AsyncMock(return_value=("connected", None))):
            result = asyncio.run(health_check())
        assert isinstance(result["uptime_seconds"], (int, float))
        assert result["uptime_seconds"] > 0

    def test_uptime_seconds_rounded_two_decimals(self):
        with patch("app.main.check_db_connection", new=AsyncMock(return_value=("connected", None))):
            result = asyncio.run(health_check())
        assert result["uptime_seconds"] == round(result["uptime_seconds"], 2)

    def test_returns_uptime_string(self):
        with patch("app.main.check_db_connection", new=AsyncMock(return_value=("connected", None))):
            result = asyncio.run(health_check())
        assert isinstance(result["uptime"], str)
        assert len(result["uptime"]) > 0
        assert result["uptime"].endswith("s")

    def test_returns_db_status_connected(self):
        with patch("app.main.check_db_connection", new=AsyncMock(return_value=("connected", None))):
            result = asyncio.run(health_check())
        assert result["db_status"] == "connected"
        assert "db_error" not in result

    def test_db_disconnected_returns_status_and_error(self):
        """DB 异常时 db_status=disconnected，附加 db_error，HTTP 仍 200（status=ok）"""
        with patch("app.main.check_db_connection", new=AsyncMock(return_value=("disconnected", "conn refused"))):
            result = asyncio.run(health_check())
        assert result["db_status"] == "disconnected"
        assert result["db_error"] == "conn refused"
        assert result["status"] == "ok"
