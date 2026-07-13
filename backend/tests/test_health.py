"""单元测试：/api/health 端点

验证健康检查端点的响应结构，包括 timestamp 字段（ISO 8601 格式，带时区）。
使用 starlette.testclient.TestClient 同步测试。
注意：直接调用 TestClient(app).get(...) 不进入 with 上下文，因此不触发
lifespan 事件，避免 init_db / scheduler 启动的副作用。
"""
from datetime import datetime, timezone, timedelta

from starlette.testclient import TestClient

from app.main import app
from config import settings


def test_health_returns_ok_status():
    """健康检查应返回 status='ok'"""
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"


def test_health_contains_app_and_version():
    """响应应包含 app 与 version 字段，且与 settings 一致"""
    client = TestClient(app)
    resp = client.get("/api/health")
    body = resp.json()
    assert body["app"] == settings.APP_NAME
    assert body["version"] == settings.APP_VERSION


def test_health_returns_timestamp_iso8601():
    """响应应包含 timestamp 字段，且为合法 ISO 8601 字符串（带时区）"""
    client = TestClient(app)
    resp = client.get("/api/health")
    body = resp.json()
    assert "timestamp" in body, "响应缺少 timestamp 字段"
    parsed = datetime.fromisoformat(body["timestamp"])
    assert parsed.tzinfo is not None, "timestamp 必须带时区信息"


def test_health_timestamp_close_to_now():
    """timestamp 应与当前 UTC 时间接近（差值 < 5 秒），保证对时有效性"""
    client = TestClient(app)
    before = datetime.now(timezone.utc)
    resp = client.get("/api/health")
    after = datetime.now(timezone.utc)
    body = resp.json()
    parsed = datetime.fromisoformat(body["timestamp"])
    assert before - timedelta(seconds=5) <= parsed <= after + timedelta(seconds=5), (
        f"timestamp {parsed} 不在 [{before}, {after}] 附近 5 秒内"
    )
