"""集成测试：/api/health 端点 - 跨模块交互验证

补充 test_health.py（单测）未覆盖的集成层面：
1. 路由挂载位置：health 端点位于 /api/health，不在 /api/v1 前缀下（系统级端点）
2. timestamp 单调递增：连续两次请求，timestamp 不缓存且递增（边界验证项）
3. Content-Type 头：FastAPI 响应序列化为 application/json
4. timestamp 时区为 UTC：偏移量精确为 +00:00（对时功能跨时区一致性）
5. app 字段与 FastAPI 实例 title 一致：config.settings -> app 构造 -> 响应 链路一致性
6. 路由共存：health 端点与 /api/v1 业务路由在同 app 实例上共存无冲突
"""
from datetime import datetime, timezone, timedelta
import time

from starlette.testclient import TestClient

from app.main import app
from config import settings


def test_health_endpoint_not_under_api_v1_prefix():
    """health 端点应挂在 /api/health，而非 /api/v1/health

    系统级端点独立于版本化 API 前缀，便于监控探针直接访问。
    """
    client = TestClient(app)
    # /api/health 可达
    resp = client.get("/api/health")
    assert resp.status_code == 200
    # /api/v1/health 不可达（404，证明未误挂到 v1 路由组）
    resp_v1 = client.get("/api/v1/health")
    assert resp_v1.status_code == 404, "health 端点不应挂在 /api/v1 前缀下"


def test_health_timestamp_monotonic_increasing():
    """连续两次请求，timestamp 应单调递增（证明不缓存）

    边界验证项：若端点错误缓存时间，两次请求将返回相同 timestamp。
    """
    client = TestClient(app)
    resp1 = client.get("/api/health")
    # 确保两次请求跨过至少一个时间切片，避免同微秒
    time.sleep(0.01)
    resp2 = client.get("/api/health")
    ts1 = datetime.fromisoformat(resp1.json()["timestamp"])
    ts2 = datetime.fromisoformat(resp2.json()["timestamp"])
    assert ts2 > ts1, (
        f"timestamp 未单调递增：第一次={ts1}，第二次={ts2}（可能被缓存）"
    )


def test_health_response_content_type_json():
    """响应 Content-Type 应为 application/json（FastAPI 序列化集成）"""
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.headers["content-type"].startswith("application/json"), (
        f"Content-Type 非 application/json: {resp.headers['content-type']}"
    )


def test_health_timestamp_timezone_is_utc():
    """timestamp 时区偏移应为 +00:00（UTC），保证跨时区对时一致

    设计决策：选 UTC 而非本地时间，避免服务器时区变化导致输出跳变。
    """
    client = TestClient(app)
    resp = client.get("/api/health")
    ts_str = resp.json()["timestamp"]
    parsed = datetime.fromisoformat(ts_str)
    # UTC 偏移量应为 0
    assert parsed.utcoffset() == timedelta(0), (
        f"timestamp 非 UTC：偏移量={parsed.utcoffset()}，字符串={ts_str}"
    )


def test_health_app_field_matches_app_title():
    """响应 app 字段应与 FastAPI 实例 title 一致

    验证 config.settings -> FastAPI(title=...) -> health_check(app=settings.APP_NAME)
    链路两端读取同一配置源，值一致。
    """
    client = TestClient(app)
    resp = client.get("/api/health")
    body = resp.json()
    assert body["app"] == app.title, (
        f"app 字段({body['app']}) 与 app.title({app.title}) 不一致"
    )
    assert body["app"] == settings.APP_NAME


def test_health_coexists_with_v1_routes():
    """health 端点与 /api/v1 业务路由在同一 app 实例共存无冲突

    回归验证：新增 timestamp 字段不影响其他路由注册。
    抽查一个 v1 路由路径确认 app 仍正常挂载业务路由。
    """
    client = TestClient(app)
    # health 可达
    assert client.get("/api/health").status_code == 200
    # 任一 v1 业务路径应返回非 404（路由仍存在；具体状态码视鉴权/参数而定）
    # 选用 search 路由的某个静态/列表端点验证路由注册未被破坏
    routes = {r.path for r in app.routes}
    assert any(p.startswith("/api/v1/") for p in routes), (
        "app 未挂载任何 /api/v1 业务路由"
    )
