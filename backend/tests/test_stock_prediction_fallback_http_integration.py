"""集成测试：个股预测兜底 - HTTP 全链路 + 优先级 + 缓存隔离 + 响应模式验证。

本测试补充 test_stock_prediction_fallback_integration.py 未覆盖的边界：
1. HTTP 全链路：FastAPI 路由匹配 -> 请求校验 -> 响应序列化 -> JSON 结构
2. 置信度优先级：低置信度先于模板兜底（400 拒绝，不走兜底）
3. 缓存隔离：不同股票 / 不同时段各自独立缓存
4. fallback + cached 共存：缓存命中兜底结果时两字段同时为 True
5. 响应模式完整性：所有文档字段（content/confidence/data_snapshot/source_urls/fetch_timestamp）存在
6. 无效时段校验：horizon 非法时返回 400（不触发兜底）
7. LLM_API_KEY 缺失：返回 500（不触发兜底）

使用 httpx.AsyncClient + ASGITransport，保证 DB setup 与请求在同一事件循环。
"""
import json
from datetime import date
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.database import Base, get_db
from app.routers.prediction import router as prediction_router
from app.routers import prediction as pred_mod


# --------------------------------------------------------------------------
# 测试夹具
# --------------------------------------------------------------------------

@pytest_asyncio.fixture
async def memory_db():
    """内存 SQLite + 全表建表"""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        import app.models.stock  # noqa: F401
        import app.models.news  # noqa: F401
        import app.models.user  # noqa: F401
        import app.models.ai  # noqa: F401
        import app.models.chat_cache  # noqa: F401
        import app.models.holding  # noqa: F401
        import app.models.tracking  # noqa: F401
        import app.models.user_config  # noqa: F401
        import app.models.prediction  # noqa: F401
        import app.models.sector  # noqa: F401
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        await session.close()
        await engine.dispose()


@pytest_asyncio.fixture
async def app_client(memory_db):
    """构建 FastAPI app + httpx AsyncClient，覆盖 get_db 依赖"""
    app = FastAPI()
    app.include_router(prediction_router, prefix="/api/v1", tags=["prediction"])

    async def override_get_db():
        yield memory_db

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield app, client


@pytest.fixture
def mock_deps(monkeypatch):
    """mock 外部依赖：LLM + 数据引擎"""
    monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key")

    fetch_mock = AsyncMock(return_value={
        "structured_data": {
            "name": "贵州茅台",
            "code": "600519",
            "latest_price": 1685.50,
            "open_price": 1670.00,
            "volume": 23456789,
            "key_events": ["半年报业绩超预期"],
        },
        "confidence_label": "高",
        "source_urls": ["http://example.com/quote"],
        "fetch_timestamp": "2026-07-11 10:30:00",
    })
    monkeypatch.setattr(pred_mod, "fetch_stock_data", fetch_mock)

    llm_mock = AsyncMock(return_value={
        "content": "## 模块一：核心结论\n短期看多。\n## 模块二：数据依据\n- 价格 1685.50\n"
    })
    monkeypatch.setattr("app.services.llm.chat", llm_mock)

    return {"fetch": fetch_mock, "llm": llm_mock}


async def _insert_template(db, scene, skill_detail, is_active=1, is_deleted=0, id_="t"):
    """辅助：向 ai_prompts 插入一条记录"""
    await db.execute(
        text("""INSERT INTO ai_prompts (id, scene, role_name, skill_detail, is_active, is_deleted)
                VALUES (:id, :scene, '管理员', :detail, :active, :deleted)"""),
        {"id": id_, "scene": scene, "detail": skill_detail,
         "active": is_active, "deleted": is_deleted},
    )
    await db.flush()


# --------------------------------------------------------------------------
# 一、HTTP 全链路：POST /api/v1/prediction/stock
# --------------------------------------------------------------------------

class TestHttpEndpointFallback:
    """通过 HTTP 请求验证兜底全链路"""

    @pytest.mark.asyncio
    async def test_empty_ai_prompts_returns_fallback_via_http(self, app_client, mock_deps):
        """ai_prompts 表空 -> HTTP 响应含 fallback 字段"""
        _, client = app_client
        resp = await client.post("/api/v1/prediction/stock", json={
            "code": "600519", "horizon": "tomorrow",
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["code"] == 0
        data = body["data"]
        assert data["fallback"] is True
        assert data["fallback_message"] == (
            "AI模板未配置，请联系管理员。当前使用默认兜底模板进行预测分析。"
        )
        assert data["cached"] is False
        assert data["content"]
        assert data["confidence"] == "高"

    @pytest.mark.asyncio
    async def test_inactive_template_returns_fallback_via_http(self, app_client, mock_deps, memory_db):
        """is_active=0 的模板 -> HTTP 响应仍触发兜底"""
        _, client = app_client
        await _insert_template(
            memory_db, "stock_prediction_tomorrow", "停用模板",
            is_active=0, id_="t-inactive",
        )

        resp = await client.post("/api/v1/prediction/stock", json={
            "code": "600519", "horizon": "tomorrow",
        })
        body = resp.json()
        assert body["code"] == 0
        assert body["data"]["fallback"] is True

    @pytest.mark.asyncio
    async def test_three_horizons_all_trigger_fallback(self, app_client, mock_deps):
        """三个时段通过 HTTP 请求均触发兜底"""
        _, client = app_client
        for horizon in ["tomorrow", "week", "1m"]:
            resp = await client.post("/api/v1/prediction/stock", json={
                "code": "600519", "horizon": horizon,
            })
            body = resp.json()
            assert body["code"] == 0, f"时段 {horizon} 应正常返回"
            assert body["data"]["fallback"] is True, f"时段 {horizon} 应触发兜底"

    @pytest.mark.asyncio
    async def test_active_template_no_fallback_via_http(self, app_client, mock_deps, memory_db):
        """存在激活模板 -> HTTP 响应无 fallback 字段"""
        _, client = app_client
        await _insert_template(
            memory_db, "stock_prediction_tomorrow",
            "自定义模板 {{query}} {{horizon}} {{data}} {{confidence}}",
            is_active=1, id_="t-active",
        )

        resp = await client.post("/api/v1/prediction/stock", json={
            "code": "600519", "horizon": "tomorrow",
        })
        body = resp.json()
        assert body["code"] == 0
        assert "fallback" not in body["data"]


# --------------------------------------------------------------------------
# 二、置信度优先级：低置信度先于模板兜底
# --------------------------------------------------------------------------

class TestConfidencePriorityOverFallback:
    """低置信度应优先于模板兜底被检查（400 拒绝，不走兜底）"""

    @pytest.mark.asyncio
    async def test_low_confidence_returns_400_not_fallback(self, app_client, monkeypatch):
        """置信度为低 -> 返回 400，不触发兜底，不调用 LLM"""
        _, client = app_client
        monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key")

        fetch_mock = AsyncMock(return_value={
            "structured_data": {"price": 0},
            "confidence_label": "低",
            "source_urls": [],
            "fetch_timestamp": "2026-07-11 10:00:00",
        })
        monkeypatch.setattr(pred_mod, "fetch_stock_data", fetch_mock)
        llm_mock = AsyncMock()
        monkeypatch.setattr("app.services.llm.chat", llm_mock)

        resp = await client.post("/api/v1/prediction/stock", json={
            "code": "600519", "horizon": "tomorrow",
        })
        body = resp.json()
        assert body["code"] == 400
        assert "可靠预测" in body["message"]
        data = body.get("data") or {}
        assert "fallback" not in data
        assert not llm_mock.called, "低置信度不应调用 LLM"

    @pytest.mark.asyncio
    async def test_low_confidence_even_when_no_template(self, app_client, monkeypatch):
        """即使无模板 + 低置信度，也走低置信度分支（400），不走兜底"""
        _, client = app_client
        monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key")

        fetch_mock = AsyncMock(return_value={
            "structured_data": {},
            "confidence_label": "低",
            "source_urls": [],
            "fetch_timestamp": "2026-07-11 10:00:00",
        })
        monkeypatch.setattr(pred_mod, "fetch_stock_data", fetch_mock)
        monkeypatch.setattr(pred_mod, "get_active_template", AsyncMock(return_value=None))
        llm_mock = AsyncMock()
        monkeypatch.setattr("app.services.llm.chat", llm_mock)

        resp = await client.post("/api/v1/prediction/stock", json={
            "code": "600519", "horizon": "tomorrow",
        })
        body = resp.json()
        assert body["code"] == 400
        assert not llm_mock.called


# --------------------------------------------------------------------------
# 三、缓存隔离：不同股票 / 不同时段各自独立
# --------------------------------------------------------------------------

class TestCacheIsolation:
    """缓存按 (query, horizon, search_date) 三元组隔离"""

    @pytest.mark.asyncio
    async def test_different_stocks_have_separate_caches(self, app_client, mock_deps):
        """两只不同股票各自缓存，互不干扰"""
        _, client = app_client
        # 股票 A
        await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        # 股票 B
        mock_deps["fetch"].return_value["structured_data"]["name"] = "宁德时代"
        mock_deps["fetch"].return_value["structured_data"]["code"] = "300750"
        mock_deps["llm"].return_value = {"content": "B 的报告"}
        await client.post("/api/v1/prediction/stock", json={"code": "300750", "horizon": "tomorrow"})

        # 第二次请求 A -> 应命中 A 的缓存
        mock_deps["llm"].reset_mock()
        mock_deps["fetch"].reset_mock()
        resp = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        body = resp.json()
        assert body["data"]["cached"] is True
        assert not mock_deps["llm"].called, "股票 A 应命中自己的缓存"
        assert not mock_deps["fetch"].called

    @pytest.mark.asyncio
    async def test_different_horizons_have_separate_caches(self, app_client, mock_deps):
        """同一股票不同时段各自缓存"""
        _, client = app_client
        await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "week"})

        # 第二次请求 tomorrow -> 命中 tomorrow 缓存
        mock_deps["llm"].reset_mock()
        mock_deps["fetch"].reset_mock()
        resp = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        body = resp.json()
        assert body["data"]["cached"] is True
        assert body["data"]["fallback"] is True, "缓存命中时应保留 fallback 标记"
        assert not mock_deps["llm"].called


# --------------------------------------------------------------------------
# 四、fallback + cached 共存
# --------------------------------------------------------------------------

class TestFallbackAndCachedCoexistence:
    """缓存命中兜底结果时，fallback 和 cached 应同时为 True"""

    @pytest.mark.asyncio
    async def test_cache_hit_fallback_result_has_both_flags(self, app_client, mock_deps):
        """兜底结果缓存后，同日再请求 -> cached=True 且 fallback=True"""
        _, client = app_client
        first = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        assert first.json()["data"]["fallback"] is True
        assert first.json()["data"]["cached"] is False

        second = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        data = second.json()["data"]
        assert data["cached"] is True
        assert data["fallback"] is True
        assert data["fallback_message"] == (
            "AI模板未配置，请联系管理员。当前使用默认兜底模板进行预测分析。"
        )

    @pytest.mark.asyncio
    async def test_cache_hit_content_consistent(self, app_client, mock_deps):
        """缓存命中时 content 与首次一致"""
        _, client = app_client
        first = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        second = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        assert second.json()["data"]["content"] == first.json()["data"]["content"]


# --------------------------------------------------------------------------
# 五、响应模式完整性
# --------------------------------------------------------------------------

class TestResponseSchemaCompleteness:
    """兜底响应应包含所有文档字段"""

    @pytest.mark.asyncio
    async def test_fallback_response_has_all_documented_fields(self, app_client, mock_deps):
        """兜底响应字段集合包含所有文档字段"""
        _, client = app_client
        resp = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        data = resp.json()["data"]
        required = {
            "content", "confidence", "data_snapshot", "source_urls",
            "fetch_timestamp", "cached", "fallback", "fallback_message",
        }
        assert required.issubset(data.keys()), f"缺少字段: {required - set(data.keys())}"

    @pytest.mark.asyncio
    async def test_normal_response_has_no_fallback_fields(self, app_client, mock_deps, memory_db):
        """正常响应（有模板）不应包含 fallback 字段"""
        _, client = app_client
        await _insert_template(
            memory_db, "stock_prediction_tomorrow",
            "自定义模板 {{query}}", is_active=1, id_="t-schema",
        )

        resp = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        data = resp.json()["data"]
        assert "fallback" not in data
        assert "fallback_message" not in data
        # 基础字段仍存在
        for field in ["content", "confidence", "data_snapshot", "source_urls", "fetch_timestamp", "cached"]:
            assert field in data, f"正常响应缺少 {field}"

    @pytest.mark.asyncio
    async def test_data_snapshot_is_dict(self, app_client, mock_deps):
        """data_snapshot 应为对象（dict）"""
        _, client = app_client
        resp = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        data = resp.json()["data"]
        assert isinstance(data["data_snapshot"], dict)
        assert data["data_snapshot"]["name"] == "贵州茅台"

    @pytest.mark.asyncio
    async def test_source_urls_is_list(self, app_client, mock_deps):
        """source_urls 应为列表"""
        _, client = app_client
        resp = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        data = resp.json()["data"]
        assert isinstance(data["source_urls"], list)
        assert len(data["source_urls"]) > 0


# --------------------------------------------------------------------------
# 六、无效时段校验（不走兜底）
# --------------------------------------------------------------------------

class TestInvalidHorizonValidation:
    """无效时段应返回 400，不触发兜底"""

    @pytest.mark.asyncio
    async def test_invalid_horizon_returns_400(self, app_client, mock_deps):
        """非法 horizon -> 400"""
        _, client = app_client
        resp = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "invalid"})
        body = resp.json()
        assert body["code"] == 400
        assert "无效的预测时段" in body["message"]

    @pytest.mark.asyncio
    async def test_invalid_horizon_does_not_call_llm(self, app_client, mock_deps):
        """非法 horizon 不应调用 LLM"""
        _, client = app_client
        mock_deps["llm"].reset_mock()
        await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "3m"})
        assert not mock_deps["llm"].called

    @pytest.mark.asyncio
    async def test_missing_horizon_field_returns_422(self, app_client, mock_deps):
        """缺少 horizon 字段 -> 422 校验错误"""
        _, client = app_client
        resp = await client.post("/api/v1/prediction/stock", json={"code": "600519"})
        assert resp.status_code == 422


# --------------------------------------------------------------------------
# 七、LLM_API_KEY 缺失（不走兜底）
# --------------------------------------------------------------------------

class TestMissingApiKeyNoFallback:
    """未配置 LLM_API_KEY 时返回 500，不触发兜底"""

    @pytest.mark.asyncio
    async def test_no_api_key_returns_500(self, app_client, monkeypatch):
        """无 API Key -> 500，不走兜底"""
        _, client = app_client
        monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "")
        resp = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        body = resp.json()
        assert body["code"] == 500
        assert "LLM API Key" in body["message"]


# --------------------------------------------------------------------------
# 八、data_snapshot 结构化数据注入验证（HTTP 层）
# --------------------------------------------------------------------------

class TestDataSnapshotInjectionHttp:
    """HTTP 响应中的 data_snapshot 应包含完整结构化数据"""

    @pytest.mark.asyncio
    async def test_data_snapshot_contains_all_fields(self, app_client, mock_deps):
        """data_snapshot 应包含 price/volume/key_events 等字段"""
        _, client = app_client
        resp = await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        snapshot = resp.json()["data"]["data_snapshot"]
        assert snapshot["latest_price"] == 1685.50
        assert snapshot["open_price"] == 1670.00
        assert snapshot["volume"] == 23456789
        assert "半年报业绩超预期" in snapshot["key_events"]

    @pytest.mark.asyncio
    async def test_llm_receives_structured_data(self, app_client, mock_deps):
        """LLM system 消息应包含 data_snapshot 中的具体字段值"""
        _, client = app_client
        await client.post("/api/v1/prediction/stock", json={"code": "600519", "horizon": "tomorrow"})
        system_content = mock_deps["llm"].call_args.args[0][0]["content"]
        assert "1685.5" in system_content
        assert "贵州茅台" in system_content
        assert "半年报业绩超预期" in system_content
        assert "{{query}}" not in system_content
        assert "{{data}}" not in system_content
