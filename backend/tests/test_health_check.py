"""
test_health_check.py — 健康检查端点单元测试

验证 GET /api/health 返回的 hostname 字段。
"""
import socket

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


class TestHealthCheckHostname:
    """验证 /api/health 新增 hostname 字段"""

    def test_health_check_contains_hostname(self):
        """返回 JSON 中必须包含 hostname 字段"""
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert "hostname" in data, f"响应缺少 hostname 字段: {data}"

    def test_health_check_hostname_is_string(self):
        """hostname 字段类型必须为 str"""
        resp = client.get("/api/health")
        data = resp.json()
        assert isinstance(data["hostname"], str), (
            f"hostname 应为 str，实际类型: {type(data['hostname'])}"
        )

    def test_health_check_hostname_matches_socket(self):
        """hostname 值应与 socket.gethostname() 一致"""
        resp = client.get("/api/health")
        data = resp.json()
        assert data["hostname"] == socket.gethostname(), (
            f"hostname 不匹配: api={data['hostname']}, socket={socket.gethostname()}"
        )

    def test_health_check_preserves_original_fields(self):
        """原有字段 status、app、version 应保持不变"""
        resp = client.get("/api/health")
        data = resp.json()
        assert data["status"] == "ok"
        assert "app" in data
        assert "version" in data
        assert data["app"] != ""
        assert data["version"] != ""
