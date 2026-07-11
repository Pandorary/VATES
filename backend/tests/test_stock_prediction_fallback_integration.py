"""集成测试：个股预测默认兜底模板 - 跨模块协作验证。

本测试在真实 SQLite 内存数据库上运行，验证以下跨模块行为：
1. ai_prompts 表无激活模板时 -> predict_stock 触发兜底，响应携带 fallback 字段
2. 兜底结果正确写入 prediction_cache 表
3. 同日再次请求 -> 命中缓存，fallback 字段随缓存正确返回
4. ai_prompts 表有激活模板时 -> 不触发兜底，响应无 fallback 字段
5. 行业预测在无模板时仍返回 400（回归验证）
6. data_snapshot 结构化数据正确注入兜底模板
7. 复盘（review）在无模板时仍返回 400（回归验证）

与 test_stock_prediction_fallback.py 的区别：
- 单测使用 MagicMock 模拟 db，仅验证函数行为
- 集成测试使用真实 SQLite，验证 SQL/ORM/缓存序列化等跨层协作
"""
import json
from datetime import date
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base
from app.routers.prediction import (
    DEFAULT_STOCK_PREDICTION_PROMPT,
    StockPredictionRequest,
    predict_stock,
)
from app.routers import prediction as pred_mod
import app.routers.prediction as pred_module


# --------------------------------------------------------------------------
# 测试夹具：内存 SQLite + 表结构 + 依赖 mock
# --------------------------------------------------------------------------

@pytest_asyncio.fixture
async def memory_db():
    """创建内存 SQLite 数据库并建表"""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        # 导入所有模型以注册表结构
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


@pytest.fixture
def mock_external_deps(monkeypatch):
    """mock 外部依赖：LLM 调用 + 数据引擎采集（仅 mock 网络，保留 DB 交互）"""
    monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key-for-test")

    fetch_mock = AsyncMock(return_value={
        "structured_data": {
            "name": "贵州茅台",
            "code": "600519",
            "latest_price": 1685.50,
            "open_price": 1670.00,
            "high_price": 1690.00,
            "low_price": 1665.00,
            "volume": 23456789,
            "amount": 39567890123.45,
            "key_events": ["半年报业绩超预期", "北向资金连续净流入"],
        },
        "confidence_label": "高",
        "source_urls": ["http://example.com/quote", "http://example.com/news"],
        "fetch_timestamp": "2026-07-11 10:30:00",
    })
    monkeypatch.setattr(pred_mod, "fetch_stock_data", fetch_mock)

    llm_mock = AsyncMock(return_value={
        "content": "## 模块一：核心结论\n短期看多，目标价 1750。\n\n## 模块二：数据依据\n- 最新价 1685.50\n- 量价齐升\n"
    })
    monkeypatch.setattr("app.services.llm.chat", llm_mock)

    return {"fetch": fetch_mock, "llm": llm_mock}


# --------------------------------------------------------------------------
# 一、ai_prompts 表无激活模板 -> 触发兜底
# --------------------------------------------------------------------------

class TestFallbackTriggeredFromDbState:
    """ai_prompts 表为空 / 无激活模板时，predict_stock 应触发兜底"""

    @pytest.mark.asyncio
    async def test_empty_ai_prompts_triggers_fallback(self, memory_db, mock_external_deps):
        """ai_prompts 表无任何记录 -> 触发兜底"""
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, memory_db)

        assert resp.code == 0, "兜底应正常返回 code=0，不应 400"
        assert resp.data["fallback"] is True
        assert resp.data["fallback_message"] == (
            "AI模板未配置，请联系管理员。当前使用默认兜底模板进行预测分析。"
        )
        assert resp.data["cached"] is False
        assert "content" in resp.data and resp.data["content"]

    @pytest.mark.asyncio
    async def test_inactive_template_triggers_fallback(self, memory_db, mock_external_deps):
        """ai_prompts 有记录但 is_active=0 -> 仍触发兜底"""
        await memory_db.execute(
            text("""INSERT INTO ai_prompts (id, scene, role_name, skill_detail, is_active, is_deleted)
                    VALUES (:id, 'stock_prediction_tomorrow', '测试', '已停用模板', 0, 0)"""),
            {"id": "test-inactive-1"},
        )
        await memory_db.flush()

        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, memory_db)

        assert resp.code == 0
        assert resp.data["fallback"] is True

    @pytest.mark.asyncio
    async def test_deleted_template_triggers_fallback(self, memory_db, mock_external_deps):
        """ai_prompts 有记录但 is_deleted=1 -> 仍触发兜底"""
        await memory_db.execute(
            text("""INSERT INTO ai_prompts (id, scene, role_name, skill_detail, is_active, is_deleted)
                    VALUES (:id, 'stock_prediction_tomorrow', '测试', '已删除模板', 1, 1)"""),
            {"id": "test-deleted-1"},
        )
        await memory_db.flush()

        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, memory_db)

        assert resp.code == 0
        assert resp.data["fallback"] is True

    @pytest.mark.asyncio
    async def test_wrong_scene_template_triggers_fallback(self, memory_db, mock_external_deps):
        """ai_prompts 有其他场景的激活模板，但目标场景无 -> 触发兜底"""
        await memory_db.execute(
            text("""INSERT INTO ai_prompts (id, scene, role_name, skill_detail, is_active, is_deleted)
                    VALUES (:id, 'industry_analysis', '行业', '行业模板', 1, 0)"""),
            {"id": "test-wrong-scene"},
        )
        await memory_db.flush()

        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, memory_db)

        assert resp.code == 0
        assert resp.data["fallback"] is True


# --------------------------------------------------------------------------
# 二、兜底结果写入 prediction_cache 表
# --------------------------------------------------------------------------

class TestFallbackResultCachedInDb:
    """兜底结果应正确序列化写入 prediction_cache 表"""

    @pytest.mark.asyncio
    async def test_cache_row_written_with_fallback_fields(self, memory_db, mock_external_deps):
        """兜底生成后 prediction_cache 表应有一条记录，含 fallback 字段"""
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, memory_db)

        rows = (await memory_db.execute(
            text("""SELECT query, horizon, search_date, response
                    FROM prediction_cache WHERE query='600519' AND horizon='tomorrow'""")
        )).fetchall()

        assert len(rows) == 1, "应写入 1 条缓存记录"
        row = rows[0]
        assert row[0] == "600519"
        assert row[1] == "tomorrow"
        # SQLite 经原始 SQL 读取 Date 列返回字符串 'YYYY-MM-DD'
        assert str(row[2]) == str(date.today())

        cached_json = json.loads(row[3])
        assert cached_json["fallback"] is True
        assert cached_json["fallback_message"] == (
            "AI模板未配置，请联系管理员。当前使用默认兜底模板进行预测分析。"
        )
        assert "content" in cached_json
        assert "data_snapshot" in cached_json

    @pytest.mark.asyncio
    async def test_cache_row_for_each_horizon(self, memory_db, mock_external_deps):
        """三个时段分别请求，应写入 3 条独立缓存"""
        for horizon in ["tomorrow", "week", "1m"]:
            body = StockPredictionRequest(code="600519", horizon=horizon)
            await predict_stock(body, memory_db)

        rows = (await memory_db.execute(
            text("SELECT horizon FROM prediction_cache WHERE query='600519' ORDER BY horizon")
        )).fetchall()
        horizons_written = [r[0] for r in rows]
        assert sorted(horizons_written) == ["1m", "tomorrow", "week"]


# --------------------------------------------------------------------------
# 三、同日再次请求 -> 命中缓存
# --------------------------------------------------------------------------

class TestCacheHitReturnsFallbackFields:
    """缓存命中时 fallback 字段应随缓存正确返回"""

    @pytest.mark.asyncio
    async def test_second_request_hits_cache(self, memory_db, mock_external_deps):
        """第二次请求应命中缓存，不调用 LLM"""
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        first = await predict_stock(body, memory_db)
        assert first.data["cached"] is False
        assert first.data["fallback"] is True

        mock_external_deps["llm"].reset_mock()
        mock_external_deps["fetch"].reset_mock()

        second = await predict_stock(body, memory_db)
        assert second.data["cached"] is True
        assert second.data["fallback"] is True
        assert second.data["fallback_message"] == (
            "AI模板未配置，请联系管理员。当前使用默认兜底模板进行预测分析。"
        )
        assert not mock_external_deps["llm"].called, "缓存命中不应调用 LLM"
        assert not mock_external_deps["fetch"].called, "缓存命中不应调用 fetch"

    @pytest.mark.asyncio
    async def test_cache_content_consistent(self, memory_db, mock_external_deps):
        """缓存返回的 content / data_snapshot 应与首次生成一致"""
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        first = await predict_stock(body, memory_db)
        second = await predict_stock(body, memory_db)

        assert second.data["content"] == first.data["content"]
        assert second.data["data_snapshot"] == first.data["data_snapshot"]


# --------------------------------------------------------------------------
# 四、ai_prompts 有激活模板 -> 不触发兜底（回归）
# --------------------------------------------------------------------------

class TestActiveTemplateNoFallback:
    """ai_prompts 表有激活模板时，不应触发兜底"""

    @pytest.mark.asyncio
    async def test_active_template_suppresses_fallback(self, memory_db, mock_external_deps):
        """存在激活模板时响应无 fallback 字段"""
        await memory_db.execute(
            text("""INSERT INTO ai_prompts (id, scene, role_name, skill_detail, is_active, is_deleted)
                    VALUES (:id, 'stock_prediction_tomorrow', '管理员',
                            '自定义模板 {{query}} {{horizon}} {{data}} {{confidence}}', 1, 0)"""),
            {"id": "test-active-1"},
        )
        await memory_db.flush()

        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, memory_db)

        assert resp.code == 0
        assert "fallback" not in resp.data
        assert "fallback_message" not in resp.data

        # LLM 应收到自定义模板内容
        system_content = mock_external_deps["llm"].call_args.args[0][0]["content"]
        assert "自定义模板" in system_content
        assert "核心结论" not in system_content, "不应包含默认模板内容"


# --------------------------------------------------------------------------
# 五、行业预测无模板仍返回 400（回归）
# --------------------------------------------------------------------------

class TestIndustryPredictionRegression:
    """行业预测不在兜底范围内，无模板时应返回 400"""

    @pytest.mark.asyncio
    async def test_industry_no_template_returns_400(self, memory_db, monkeypatch):
        """行业预测无激活模板 -> 400 错误"""
        from app.routers.prediction import IndustryPredictionRequest, predict_industry

        monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key")

        fetch_mock = AsyncMock(return_value={
            "structured_data": {"name": "白酒"},
            "confidence_label": "高",
            "source_urls": [],
            "fetch_timestamp": "2026-07-11 10:00:00",
        })
        monkeypatch.setattr(pred_mod, "fetch_industry_data", fetch_mock)

        body = IndustryPredictionRequest(name="白酒")
        resp = await predict_industry(body, memory_db)

        assert resp.code == 400
        assert "未配置" in resp.message or "模板" in resp.message
        assert resp.data is None


# --------------------------------------------------------------------------
# 六、data_snapshot 结构化数据正确注入兜底模板
# --------------------------------------------------------------------------

class TestDataSnapshotInjection:
    """data_snapshot 中的结构化数据应正确注入到兜底模板"""

    @pytest.mark.asyncio
    async def test_structured_data_injected_into_prompt(self, memory_db, mock_external_deps):
        """注入的 price/volume/key_events 等字段应出现在 LLM system 消息中"""
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, memory_db)

        system_content = mock_external_deps["llm"].call_args.args[0][0]["content"]

        # 占位符全部替换
        assert "{{query}}" not in system_content
        assert "{{horizon}}" not in system_content
        assert "{{data}}" not in system_content
        assert "{{confidence}}" not in system_content

        # 结构化数据字段应被注入
        assert "1685.5" in system_content, "latest_price 应注入"
        assert "贵州茅台" in system_content, "name 应注入"
        assert "半年报业绩超预期" in system_content, "key_events 应注入"

        # 股票代码和时段标签应注入
        assert "600519" in system_content
        assert "下一交易日" in system_content
        assert "高" in system_content

    @pytest.mark.asyncio
    async def test_horizon_label_correct_for_each_horizon(self, memory_db, mock_external_deps):
        """三个时段应注入对应的 horizon 标签"""
        expected_labels = {
            "tomorrow": "下一交易日",
            "week": "未来5个交易日",
            "1m": "未来1个月",
        }
        for horizon, label in expected_labels.items():
            mock_external_deps["llm"].reset_mock()
            body = StockPredictionRequest(code="600519", horizon=horizon)
            await predict_stock(body, memory_db)
            system_content = mock_external_deps["llm"].call_args.args[0][0]["content"]
            assert label in system_content, f"时段 {horizon} 应注入标签 {label}"

    @pytest.mark.asyncio
    async def test_response_data_snapshot_matches_input(self, memory_db, mock_external_deps):
        """响应中的 data_snapshot 应与 fetch_stock_data 返回的一致"""
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, memory_db)

        snapshot = resp.data["data_snapshot"]
        assert snapshot["latest_price"] == 1685.50
        assert snapshot["name"] == "贵州茅台"
        assert snapshot["code"] == "600519"
        assert "key_events" in snapshot


# --------------------------------------------------------------------------
# 七、兜底模板内容与常量一致
# --------------------------------------------------------------------------

class TestDefaultPromptUsedAsSystemPrompt:
    """兜底时 LLM 收到的 system 消息应基于 DEFAULT_STOCK_PREDICTION_PROMPT"""

    @pytest.mark.asyncio
    async def test_system_prompt_contains_five_modules(self, memory_db, mock_external_deps):
        """LLM system 消息应包含五模块标识"""
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, memory_db)

        system_content = mock_external_deps["llm"].call_args.args[0][0]["content"]
        for module in ["核心结论", "数据依据", "多空逻辑", "置信度评估", "失效条件"]:
            assert module in system_content, f"LLM 未收到模块: {module}"


# --------------------------------------------------------------------------
# 八、复盘（review）无模板仍返回 400（回归）
# --------------------------------------------------------------------------

class TestReviewRegression:
    """手动复盘不在兜底范围内，无模板时应返回 400"""

    @pytest.mark.asyncio
    async def test_review_no_template_returns_400(self, memory_db, monkeypatch):
        """复盘无激活模板 -> 400 错误"""
        # 先插入一条预测记录用于复盘
        await memory_db.execute(
            text("""INSERT INTO prediction_records
                    (id, user_id, type, code, name, horizon, prediction_content,
                     confidence_label, status, is_deleted, created_at, updated_at)
                    VALUES (:id, 1, 'stock', '600519', '贵州茅台', 'tomorrow',
                            '旧预测内容', '高', 'tracking', 0, '2026-07-11 10:00:00', '2026-07-11 10:00:00')"""),
            {"id": "pred-review-test"},
        )
        await memory_db.flush()

        from app.routers.prediction import trigger_review

        monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key")

        fetch_mock = AsyncMock(return_value={
            "structured_data": {"price": 1700.0},
            "confidence_label": "高",
            "source_urls": [],
            "fetch_timestamp": "2026-07-11 11:00:00",
        })
        monkeypatch.setattr(pred_mod, "fetch_stock_data", fetch_mock)

        resp = await trigger_review("pred-review-test", memory_db)

        assert resp.code == 400
        assert "未配置" in resp.message or "模板" in resp.message


# --------------------------------------------------------------------------
# 九、调用日志写入（跨模块：prediction -> ai_call_logs）
# --------------------------------------------------------------------------

class TestCallLogIntegration:
    """兜底触发时应正确写入 ai_call_logs 调用日志"""

    @pytest.mark.asyncio
    async def test_call_log_written_on_fallback(self, memory_db, mock_external_deps):
        """兜底生成后 ai_call_logs 表应有一条记录"""
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, memory_db)

        rows = (await memory_db.execute(
            text("SELECT scene, confidence_label FROM ai_call_logs WHERE scene='stock_prediction_tomorrow'")
        )).fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "stock_prediction_tomorrow"
        assert rows[0][1] == "高"
