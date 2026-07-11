"""集成测试：持仓诊断回归验证 - 确认个股预测兜底改动未影响 holding.py。

背景：
- prediction.py 新增了 DEFAULT_STOCK_PREDICTION_PROMPT 兜底模板
- holding.py 历史上已有独立的 DIAGNOSE_PROMPT 硬编码兜底（position_diagnosis 场景）
- 两者互不干扰：持仓诊断不应使用个股预测的兜底模板，也不应返回 fallback 字段

验证清单对应项：
- 回归验证 4：确认持仓诊断功能未受影响

跨模块验证点：
1. position_diagnosis 模板缺失时 -> holding.py 使用自己的 DIAGNOSE_PROMPT，而非 prediction 的默认模板
2. 持仓诊断响应不含 fallback / fallback_message 字段（与个股预测响应结构隔离）
3. position_diagnosis 模板存在时 -> holding.py 使用自定义模板，不触发任何兜底
4. 持仓诊断能正常返回内容（端到端流程正常）
"""
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base
from app.routers.holding import DIAGNOSE_PROMPT, diagnose_holding
from app.routers import prediction as pred_mod


# --------------------------------------------------------------------------
# 测试夹具
# --------------------------------------------------------------------------

@pytest_asyncio.fixture
async def memory_db():
    """创建内存 SQLite 数据库并建表"""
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
async def holding_db(memory_db):
    """在内存 DB 中插入一条持仓记录，返回带数据的 session"""
    await memory_db.execute(
        text("""INSERT INTO holdings (id, user_id, code, name, cost_price, shares,
                total_assets, is_deleted, created_at, updated_at)
                VALUES (1, 1, '600519', '贵州茅台', 1600.00, 100,
                        160000.00, 0, '2026-07-11 10:00:00', '2026-07-11 10:00:00')"""),
    )
    await memory_db.flush()
    return memory_db


@pytest.fixture
def mock_holding_deps(monkeypatch):
    """mock 持仓诊断的外部依赖：行情 + LLM（保留 DB 交互）"""
    monkeypatch.setattr("app.routers.holding.settings.LLM_API_KEY", "fake-key")

    # get_quote 在 holding.py 函数内部导入，patch 源头
    quote_mock = AsyncMock(return_value=None)  # 返回 None -> 使用 cost_price 作为 current_price
    monkeypatch.setattr("app.services.data_engine.get_quote", quote_mock)

    llm_mock = AsyncMock(return_value={
        "content": "## 持仓诊断\n盈利良好，建议持有。\n\n## 操作建议\n继续持有。"
    })
    monkeypatch.setattr("app.routers.holding.llm_chat", llm_mock)

    return {"quote": quote_mock, "llm": llm_mock}


# --------------------------------------------------------------------------
# 一、持仓诊断在无模板时使用自己的 DIAGNOSE_PROMPT（而非 prediction 的兜底模板）
# --------------------------------------------------------------------------

class TestHoldingDiagnoseUsesOwnFallback:
    """position_diagnosis 模板缺失时，holding.py 应使用 DIAGNOSE_PROMPT"""

    @pytest.mark.asyncio
    async def test_diagnose_returns_success_without_template(self, holding_db, mock_holding_deps):
        """无 position_diagnosis 模板时持仓诊断应正常返回（不报错）"""
        resp = await diagnose_holding(1, holding_db)
        assert resp.code == 0, "持仓诊断应正常返回 code=0"
        assert resp.data is not None
        assert "content" in resp.data
        assert resp.data["content"]

    @pytest.mark.asyncio
    async def test_diagnose_uses_diagnose_prompt_not_prediction_default(self, holding_db, mock_holding_deps):
        """LLM 收到的 system 消息应基于 DIAGNOSE_PROMPT，而非 DEFAULT_STOCK_PREDICTION_PROMPT"""
        await diagnose_holding(1, holding_db)
        system_content = mock_holding_deps["llm"].call_args.args[0][0]["content"]

        # 应包含 DIAGNOSE_PROMPT 的特征文案
        assert "持仓诊断" in system_content or "操作建议" in system_content, (
            "持仓诊断应使用 DIAGNOSE_PROMPT（含「持仓诊断」「操作建议」标识）"
        )
        # 不应包含个股预测兜底模板的五模块标识
        assert "失效条件" not in system_content, (
            "持仓诊断不应使用 DEFAULT_STOCK_PREDICTION_PROMPT（含「失效条件」模块）"
        )
        # 不应包含个股预测兜底模板的引导语
        assert "你是一位严谨的A股分析师" not in system_content, (
            "持仓诊断不应使用个股预测兜底模板的开头语"
        )

    @pytest.mark.asyncio
    async def test_diagnose_response_has_no_fallback_fields(self, holding_db, mock_holding_deps):
        """持仓诊断响应不应包含 fallback / fallback_message 字段"""
        resp = await diagnose_holding(1, holding_db)
        assert "fallback" not in resp.data, "持仓诊断响应不应有 fallback 字段"
        assert "fallback_message" not in resp.data, "持仓诊断响应不应有 fallback_message 字段"

    @pytest.mark.asyncio
    async def test_diagnose_prompt_placeholders_replaced(self, holding_db, mock_holding_deps):
        """DIAGNOSE_PROMPT 的占位符应被正确替换"""
        await diagnose_holding(1, holding_db)
        system_content = mock_holding_deps["llm"].call_args.args[0][0]["content"]
        # DIAGNOSE_PROMPT 使用 {name} {code} {cost_price} 等 format 占位符
        assert "贵州茅台" in system_content, "name 应被替换"
        assert "600519" in system_content, "code 应被替换"
        assert "1600.0" in system_content, "cost_price 应被替换"
        # 不应残留未替换的占位符
        assert "{name}" not in system_content
        assert "{code}" not in system_content
        assert "{cost_price}" not in system_content


# --------------------------------------------------------------------------
# 二、持仓诊断在有模板时使用自定义模板（不触发任何兜底）
# --------------------------------------------------------------------------

class TestHoldingDiagnoseWithCustomTemplate:
    """position_diagnosis 模板存在时，holding.py 应使用自定义模板"""

    @pytest.mark.asyncio
    async def test_uses_custom_template_when_present(self, holding_db, mock_holding_deps, monkeypatch):
        """存在激活的 position_diagnosis 模板时应使用它"""
        await holding_db.execute(
            text("""INSERT INTO ai_prompts (id, scene, role_name, skill_detail, is_active, is_deleted)
                    VALUES (:id, 'position_diagnosis', '管理员',
                            '自定义持仓模板 {{name}} {{code}} {{cost_price}} {{current_price}} {{shares}} {{market_value}} {{profit_amount}} {{profit_pct}} {{recent_quotes}}', 1, 0)"""),
            {"id": "test-holding-tpl"},
        )
        await holding_db.flush()

        await diagnose_holding(1, holding_db)
        system_content = mock_holding_deps["llm"].call_args.args[0][0]["content"]
        assert "自定义持仓模板" in system_content, "应使用自定义模板"
        assert "持仓诊断" not in system_content or "自定义持仓模板" in system_content, (
            "不应同时使用 DIAGNOSE_PROMPT"
        )

    @pytest.mark.asyncio
    async def test_custom_template_response_no_fallback(self, holding_db, mock_holding_deps):
        """使用自定义模板时响应也不应有 fallback 字段"""
        await holding_db.execute(
            text("""INSERT INTO ai_prompts (id, scene, role_name, skill_detail, is_active, is_deleted)
                    VALUES (:id, 'position_diagnosis', '管理员', '模板 {{name}}', 1, 0)"""),
            {"id": "test-holding-tpl2"},
        )
        await holding_db.flush()

        resp = await diagnose_holding(1, holding_db)
        assert "fallback" not in resp.data
        assert "fallback_message" not in resp.data


# --------------------------------------------------------------------------
# 三、holding.py 与 prediction.py 的兜底常量相互独立
# --------------------------------------------------------------------------

class TestHoldingAndPredictionFallbacksIndependent:
    """两个模块的兜底常量应相互独立"""

    def test_diagnose_prompt_different_from_prediction_default(self):
        """DIAGNOSE_PROMPT 与 DEFAULT_STOCK_PREDICTION_PROMPT 应是完全不同的字符串"""
        from app.routers.prediction import DEFAULT_STOCK_PREDICTION_PROMPT
        assert DIAGNOSE_PROMPT != DEFAULT_STOCK_PREDICTION_PROMPT, (
            "两个兜底模板常量不应相同"
        )
        # 内容特征应不同
        assert "失效条件" in DEFAULT_STOCK_PREDICTION_PROMPT
        assert "失效条件" not in DIAGNOSE_PROMPT
        assert "操作建议" in DIAGNOSE_PROMPT
        assert "操作建议" not in DEFAULT_STOCK_PREDICTION_PROMPT

    def test_diagnose_prompt_uses_format_style_placeholders(self):
        """DIAGNOSE_PROMPT 使用 {name} 风格占位符（str.format），与 prediction 的 {{query}} 风格不同"""
        assert "{name}" in DIAGNOSE_PROMPT
        assert "{code}" in DIAGNOSE_PROMPT
        # 不应使用 prediction 风格的占位符
        assert "{{query}}" not in DIAGNOSE_PROMPT
        assert "{{horizon}}" not in DIAGNOSE_PROMPT


# --------------------------------------------------------------------------
# 四、持仓诊断在 stock_prediction_tomorrow 模板存在时仍走自己的场景
# --------------------------------------------------------------------------

class TestHoldingSceneIsolation:
    """stock_prediction_tomorrow 模板存在不应影响持仓诊断（场景隔离）"""

    @pytest.mark.asyncio
    async def test_stock_prediction_template_does_not_affect_holding(self, holding_db, mock_holding_deps):
        """即使 stock_prediction_tomorrow 有激活模板，持仓诊断在无 position_diagnosis 模板时仍用 DIAGNOSE_PROMPT"""
        await holding_db.execute(
            text("""INSERT INTO ai_prompts (id, scene, role_name, skill_detail, is_active, is_deleted)
                    VALUES (:id, 'stock_prediction_tomorrow', '管理员',
                            '个股预测模板 {{query}} {{horizon}}', 1, 0)"""),
            {"id": "test-scope-leak"},
        )
        await holding_db.flush()

        await diagnose_holding(1, holding_db)
        system_content = mock_holding_deps["llm"].call_args.args[0][0]["content"]
        # 持仓诊断应仍使用 DIAGNOSE_PROMPT
        assert "持仓诊断" in system_content or "操作建议" in system_content
        # 不应泄漏个股预测模板内容
        assert "个股预测模板" not in system_content
