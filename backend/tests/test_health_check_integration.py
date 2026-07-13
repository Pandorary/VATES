"""
test_health_check_integration.py — 健康检查端点集成测试

验证 /api/health 在完整 FastAPI 应用上下文中的行为：
- HTTP 状态码、Content-Type
- 响应结构完整性
- hostname 字段的运行时正确性
- 与其他模块（config/settings）的协作
"""
import socket

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


class TestHealthCheckIntegration:
    """集成测试：验证 /api/health 端点与完整应用栈的交互"""

    def test_health_returns_200(self):
        """GET /api/health 应返回 200 状态码"""
        resp = client.get("/api/health")
        assert resp.status_code == 200, f"预期 200，实际 {resp.status_code}"

    def test_health_content_type_is_json(self):
        """响应 Content-Type 应为 application/json"""
        resp = client.get("/api/health")
        assert "application/json" in resp.headers["content-type"], (
            f"Content-Type 应为 JSON，实际: {resp.headers.get('content-type')}"
        )

    def test_health_response_structure(self):
        """响应结构验证：四个字段都必须存在且类型正确"""
        resp = client.get("/api/health")
        data = resp.json()

        # 顶层字段数量
        assert len(data) == 4, f"预期 4 个字段，实际 {len(data)}: {list(data.keys())}"

        # 字段类型验证
        assert isinstance(data["status"], str), "status 应为 str"
        assert isinstance(data["app"], str), "app 应为 str"
        assert isinstance(data["version"], str), "version 应为 str"
        assert isinstance(data["hostname"], str), "hostname 应为 str"

    def test_health_hostname_is_non_empty(self):
        """hostname 值不应为空字符串"""
        resp = client.get("/api/health")
        data = resp.json()
        assert data["hostname"] != "", "hostname 不应为空字符串"

    def test_health_hostname_consistent_on_repeated_calls(self):
        """多次调用 hostname 值应保持一致（同一进程内）"""
        resp1 = client.get("/api/health")
        resp2 = client.get("/api/health")
        resp3 = client.get("/api/health")
        h1 = resp1.json()["hostname"]
        h2 = resp2.json()["hostname"]
        h3 = resp3.json()["hostname"]
        assert h1 == h2 == h3, f"hostname 多次调用不一致: {h1}, {h2}, {h3}"

    def test_health_hostname_matches_system(self):
        """hostname 应与系统 socket.gethostname() 一致"""
        resp = client.get("/api/health")
        data = resp.json()
        assert data["hostname"] == socket.gethostname(), (
            f"API hostname={data['hostname']} != system={socket.gethostname()}"
        )

    def test_health_status_is_ok(self):
        """status 字段应为 'ok'"""
        resp = client.get("/api/health")
        assert resp.json()["status"] == "ok"

    def test_health_app_version_from_settings(self):
        """app 和 version 字段应从 config.settings 正确读取"""
        resp = client.get("/api/health")
        data = resp.json()

        from config import settings
        assert data["app"] == settings.APP_NAME, (
            f"app 不匹配: {data['app']} != {settings.APP_NAME}"
        )
        assert data["version"] == settings.APP_VERSION, (
            f"version 不匹配: {data['version']} != {settings.APP_VERSION}"
        )

    def test_health_response_roundtrip(self):
        """URL 路径中 /api/health 无尾部斜杠时也能正确响应（FastAPI 默认行为）"""
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert "hostname" in resp.json()
