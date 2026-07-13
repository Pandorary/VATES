"""health_check 端点单元测试

验证 /api/health 响应包含 timestamp 字段（ISO 8601 UTC，精确到秒），
便于客户端校准时间。原有 status/app/version 字段保持不变。

直接调用 health_check() 协程，避免构建完整 app 触发 lifespan（DB/scheduler）。
import app.main 仅执行路由注册（同步 import），不触发 lifespan，安全。
"""
import re
from datetime import datetime, timezone

import pytest

from app.main import health_check


# timestamp 形如 2026-07-13T19:00:00Z
_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def _parse_ts(ts: str) -> datetime:
    """将 'Z' 后缀替换为 '+00:00' 后解析，兼容更广的 Python 版本"""
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


class TestHealthCheck:
    """health_check 协程返回值契约"""

    @pytest.mark.asyncio
    async def test_returns_required_fields(self):
        """响应必须包含 status/app/version/timestamp 四个键"""
        result = await health_check()
        assert set(result.keys()) == {"status", "app", "version", "timestamp"}

    @pytest.mark.asyncio
    async def test_status_is_ok(self):
        """status 字段恒为 'ok'"""
        result = await health_check()
        assert result["status"] == "ok"

    @pytest.mark.asyncio
    async def test_timestamp_format_iso8601(self):
        """timestamp 必须匹配 YYYY-MM-DDTHH:MM:SSZ 格式"""
        result = await health_check()
        assert _TIMESTAMP_RE.match(result["timestamp"]), (
            f"timestamp 不符合 ISO 8601 格式: {result['timestamp']}"
        )

    @pytest.mark.asyncio
    async def test_timestamp_parseable(self):
        """timestamp 必须可被 datetime.fromisoformat 解析"""
        result = await health_check()
        parsed = _parse_ts(result["timestamp"])
        assert parsed is not None

    @pytest.mark.asyncio
    async def test_timestamp_is_utc_and_current(self):
        """timestamp 必须为 UTC 且接近当前时间（5 秒误差窗口）"""
        before = datetime.now(timezone.utc)
        result = await health_check()
        after = datetime.now(timezone.utc)

        parsed = _parse_ts(result["timestamp"])
        assert parsed.tzinfo is not None, "timestamp 缺少时区信息"
        assert parsed.utcoffset().total_seconds() == 0, "timestamp 不是 UTC"
        delta_before = abs((parsed - before).total_seconds())
        delta_after = abs((after - parsed).total_seconds())
        assert delta_before < 5, f"timestamp 与调用前时间偏差过大: {delta_before}s"
        assert delta_after < 5, f"timestamp 与调用后时间偏差过大: {delta_after}s"

    @pytest.mark.asyncio
    async def test_timestamp_changes_across_calls(self):
        """连续两次调用均返回合法 timestamp（不做强不等断言，避免同秒 flaky）"""
        r1 = await health_check()
        r2 = await health_check()
        assert _TIMESTAMP_RE.match(r1["timestamp"])
        assert _TIMESTAMP_RE.match(r2["timestamp"])
        # 两次都必须可解析为合法 UTC 时间
        _parse_ts(r1["timestamp"])
        _parse_ts(r2["timestamp"])
