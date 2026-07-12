"""
TDD 测试：个股预测默认兜底模板

验证 backend/app/routers/prediction.py：
- DEFAULT_STOCK_PREDICTION_PROMPT 常量存在且符合产品说明书 3.5 节五模块规范
- predict_stock 在 template 为 None 时使用默认模板并标记 fallback_used=True
- response_data 追加 fallback: True 和 fallback_message
- 兜底结果正常写入 PredictionCache
"""
import inspect
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.routers import prediction as pred_mod
from app.routers.prediction import (
    DEFAULT_STOCK_PREDICTION_PROMPT,
    STOCK_HORIZON_LABELS,
    StockPredictionRequest,
    predict_stock,
)
from app.models.chat_cache import PredictionCache


# --------------------------------------------------------------------------
# 一、DEFAULT_STOCK_PREDICTION_PROMPT 常量规范
# --------------------------------------------------------------------------

class TestDefaultPromptConstantExists:
    """常量存在性与位置"""

    def test_constant_exists_and_is_str(self):
        assert isinstance(DEFAULT_STOCK_PREDICTION_PROMPT, str)
        assert len(DEFAULT_STOCK_PREDICTION_PROMPT) > 0

    def test_constant_defined_after_horizon_labels(self):
        """常量应在 STOCK_HORIZON_LABELS 之后定义"""
        source = inspect.getsource(pred_mod)
        labels_pos = source.find("STOCK_HORIZON_LABELS = {")
        prompt_pos = source.find("DEFAULT_STOCK_PREDICTION_PROMPT =")
        assert labels_pos != -1, "STOCK_HORIZON_LABELS 未找到"
        assert prompt_pos != -1, "DEFAULT_STOCK_PREDICTION_PROMPT 未找到"
        assert labels_pos < prompt_pos, (
            "DEFAULT_STOCK_PREDICTION_PROMPT 应在 STOCK_HORIZON_LABELS 之后定义"
        )


class TestDefaultPromptPlaceholders:
    """占位符完整性"""

    def test_contains_query_placeholder(self):
        assert "{{query}}" in DEFAULT_STOCK_PREDICTION_PROMPT

    def test_contains_horizon_placeholder(self):
        assert "{{horizon}}" in DEFAULT_STOCK_PREDICTION_PROMPT

    def test_contains_data_placeholder(self):
        assert "{{data}}" in DEFAULT_STOCK_PREDICTION_PROMPT

    def test_contains_confidence_placeholder(self):
        assert "{{confidence}}" in DEFAULT_STOCK_PREDICTION_PROMPT

    def test_all_four_placeholders_present(self):
        for ph in ["{{query}}", "{{horizon}}", "{{data}}", "{{confidence}}"]:
            assert ph in DEFAULT_STOCK_PREDICTION_PROMPT, f"缺少占位符: {ph}"


class TestDefaultPromptFiveModules:
    """五模块规范（产品说明书 3.5 节）"""

    def test_contains_core_conclusion_module(self):
        assert "核心结论" in DEFAULT_STOCK_PREDICTION_PROMPT

    def test_contains_data_basis_module(self):
        assert "数据依据" in DEFAULT_STOCK_PREDICTION_PROMPT

    def test_contains_bull_bear_logic_module(self):
        assert "多空逻辑" in DEFAULT_STOCK_PREDICTION_PROMPT

    def test_contains_confidence_assessment_module(self):
        assert "置信度评估" in DEFAULT_STOCK_PREDICTION_PROMPT

    def test_contains_invalidation_condition_module(self):
        assert "失效条件" in DEFAULT_STOCK_PREDICTION_PROMPT

    def test_all_five_modules_present(self):
        for module in ["核心结论", "数据依据", "多空逻辑", "置信度评估", "失效条件"]:
            assert module in DEFAULT_STOCK_PREDICTION_PROMPT, f"缺少模块: {module}"


class TestDefaultPromptMarkdownGuidance:
    """指导 LLM 生成 Markdown 格式报告"""

    def test_mentions_markdown(self):
        lowered = DEFAULT_STOCK_PREDICTION_PROMPT.lower()
        assert "markdown" in lowered

    def test_has_module_section_structure(self):
        """模板应包含模块化的章节标识（## 或 模块一/二/..）"""
        assert "##" in DEFAULT_STOCK_PREDICTION_PROMPT or "模块一" in DEFAULT_STOCK_PREDICTION_PROMPT


# --------------------------------------------------------------------------
# 二、predict_stock 源码层面的兜底逻辑结构
# --------------------------------------------------------------------------

class TestPredictStockSourceCodeFallback:
    """源码静态分析：兜底逻辑结构"""

    def test_old_400_return_for_missing_template_removed(self):
        """旧的 400 返回应被移除"""
        source = inspect.getsource(predict_stock)
        assert '当前AI模板未配置，请联系管理员", data=None' not in source, (
            "predict_stock 仍保留 template 为 None 时返回 400 的旧逻辑"
        )

    def test_uses_default_prompt_constant(self):
        """应引用 DEFAULT_STOCK_PREDICTION_PROMPT"""
        source = inspect.getsource(predict_stock)
        assert "DEFAULT_STOCK_PREDICTION_PROMPT" in source

    def test_has_fallback_used_flag(self):
        """应有 fallback_used 标记"""
        source = inspect.getsource(predict_stock)
        assert "fallback_used" in source

    def test_has_fallback_message_text(self):
        """应包含指定 fallback_message 文案"""
        source = inspect.getsource(predict_stock)
        assert "AI模板未配置，请联系管理员。当前使用默认兜底模板进行预测分析。" in source

    def test_has_fallback_flag_in_response(self):
        """应在响应中追加 fallback: True"""
        source = inspect.getsource(predict_stock)
        assert '"fallback"' in source or "'fallback'" in source
        assert "True" in source


# --------------------------------------------------------------------------
# 三、predict_stock 动态行为：template 为 None 时的兜底
# --------------------------------------------------------------------------

@pytest.fixture
def no_template_env(monkeypatch):
    """mock 依赖：template 返回 None，触发兜底"""
    monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key")

    fetch_mock = AsyncMock(return_value={
        "structured_data": {"price": 10.0, "name": "贵州茅台"},
        "confidence_label": "高",
        "source_urls": ["http://example.com"],
        "fetch_timestamp": "2026-07-11 10:00:00",
    })
    monkeypatch.setattr(pred_mod, "fetch_stock_data", fetch_mock)

    info_mock = AsyncMock(return_value=None)
    monkeypatch.setattr(pred_mod, "get_active_template_info", info_mock)

    llm_mock = AsyncMock(return_value={"content": "# 核心结论\n短期看多"})
    monkeypatch.setattr("app.services.llm.chat", llm_mock)

    db = MagicMock()
    execute_result = MagicMock()
    execute_result.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=execute_result)
    db.add = MagicMock()
    db.flush = AsyncMock()

    return {
        "db": db,
        "fetch": fetch_mock,
        "info": info_mock,
        "llm": llm_mock,
    }


@pytest.fixture
def with_template_env(monkeypatch):
    """mock 依赖：template 存在，不触发兜底"""
    monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key")

    fetch_mock = AsyncMock(return_value={
        "structured_data": {"price": 10.0},
        "confidence_label": "高",
        "source_urls": ["http://example.com"],
        "fetch_timestamp": "2026-07-11 10:00:00",
    })
    monkeypatch.setattr(pred_mod, "fetch_stock_data", fetch_mock)

    info_mock = AsyncMock(return_value={
        "skill_summary": "自定义摘要",
        "skill_detail": "自定义模板 {{query}} {{horizon}} {{data}} {{confidence}}",
    })
    monkeypatch.setattr(pred_mod, "get_active_template_info", info_mock)

    llm_mock = AsyncMock(return_value={"content": "报告"})
    monkeypatch.setattr("app.services.llm.chat", llm_mock)

    db = MagicMock()
    execute_result = MagicMock()
    execute_result.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=execute_result)
    db.add = MagicMock()
    db.flush = AsyncMock()

    return {
        "db": db,
        "fetch": fetch_mock,
        "info": info_mock,
        "llm": llm_mock,
    }


class TestPredictStockFallbackDynamic:
    """template 为 None 时的动态行为"""

    @pytest.mark.asyncio
    async def test_no_400_when_template_none(self, no_template_env):
        """template 为 None 时不应返回 400"""
        env = no_template_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, env["db"])
        assert resp.code != 400, "template 为 None 时不应返回 400"

    @pytest.mark.asyncio
    async def test_llm_called_when_template_none(self, no_template_env):
        """template 为 None 时仍应调用 LLM"""
        env = no_template_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, env["db"])
        assert env["llm"].called, "兜底时应仍调用 LLM"

    @pytest.mark.asyncio
    async def test_llm_receives_default_prompt(self, no_template_env):
        """LLM system 消息应基于 DEFAULT_STOCK_PREDICTION_PROMPT"""
        env = no_template_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, env["db"])
        call_args = env["llm"].call_args
        messages = call_args.args[0]
        system_content = messages[0]["content"]
        # system 内容应包含默认模板中的五模块标识
        assert "核心结论" in system_content
        assert "数据依据" in system_content
        assert "多空逻辑" in system_content

    @pytest.mark.asyncio
    async def test_llm_receives_injected_placeholders(self, no_template_env):
        """默认模板的占位符应被正确替换"""
        env = no_template_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, env["db"])
        system_content = env["llm"].call_args.args[0][0]["content"]
        assert "600519" in system_content, "query 占位符应被替换为股票代码"
        assert "下一交易日" in system_content, "horizon 占位符应被替换"
        assert "高" in system_content, "confidence 占位符应被替换"
        # 占位符应全部被替换，不应残留
        assert "{{query}}" not in system_content
        assert "{{horizon}}" not in system_content
        assert "{{data}}" not in system_content
        assert "{{confidence}}" not in system_content

    @pytest.mark.asyncio
    async def test_response_has_fallback_true(self, no_template_env):
        """兜底响应应包含 fallback: True"""
        env = no_template_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, env["db"])
        assert resp.data.get("fallback") is True

    @pytest.mark.asyncio
    async def test_response_has_fallback_message(self, no_template_env):
        """兜底响应应包含指定 fallback_message"""
        env = no_template_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, env["db"])
        assert resp.data.get("fallback_message") == (
            "AI模板未配置，请联系管理员。当前使用默认兜底模板进行预测分析。"
        )

    @pytest.mark.asyncio
    async def test_fallback_result_cached(self, no_template_env):
        """兜底结果应写入 PredictionCache"""
        env = no_template_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, env["db"])
        assert env["db"].add.called, "应调用 db.add 写入缓存"
        cache_entry = env["db"].add.call_args.args[0]
        assert isinstance(cache_entry, PredictionCache)
        assert cache_entry.query == "600519"
        assert cache_entry.horizon == "tomorrow"
        # 缓存内容应包含 fallback 标记
        cached_json = cache_entry.response
        assert '"fallback"' in cached_json
        assert "fallback_message" in cached_json

    @pytest.mark.asyncio
    async def test_fallback_result_not_cached_flag_is_false(self, no_template_env):
        """兜底首次生成时 cached 应为 False"""
        env = no_template_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, env["db"])
        assert resp.data.get("cached") is False

    @pytest.mark.asyncio
    async def test_fallback_works_for_all_horizons(self, no_template_env):
        """三个时段都应支持兜底"""
        env = no_template_env
        for horizon in ["tomorrow", "week", "1m"]:
            env["db"].reset_mock()
            body = StockPredictionRequest(code="600519", horizon=horizon)
            resp = await predict_stock(body, env["db"])
            assert resp.code != 400, f"时段 {horizon} 不应返回 400"
            assert resp.data.get("fallback") is True, f"时段 {horizon} 应标记 fallback"


class TestPredictStockNoFallbackWhenTemplateExists:
    """template 存在时不触发兜底"""

    @pytest.mark.asyncio
    async def test_no_fallback_flag_when_template_exists(self, with_template_env):
        """template 存在时响应不应包含 fallback 标记"""
        env = with_template_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, env["db"])
        assert resp.data.get("fallback") is not True
        assert "fallback_message" not in resp.data

    @pytest.mark.asyncio
    async def test_llm_receives_custom_template(self, with_template_env):
        """template 存在时 LLM 应收到自定义模板内容"""
        env = with_template_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, env["db"])
        system_content = env["llm"].call_args.args[0][0]["content"]
        assert "自定义模板" in system_content


class TestPredictStockCachedFallback:
    """缓存命中时不走兜底逻辑"""

    @pytest.mark.asyncio
    async def test_cache_hit_skips_fallback(self, monkeypatch):
        """已有缓存时直接返回，不调用 fetch/llm"""
        monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key")

        cached_entry = MagicMock()
        cached_entry.response = json.dumps({
            "content": "旧报告",
            "confidence": "高",
            "fallback": True,
            "fallback_message": "AI模板未配置，请联系管理员。当前使用默认兜底模板进行预测分析。",
        }, ensure_ascii=False)

        fetch_mock = AsyncMock()
        info_mock = AsyncMock()
        llm_mock = AsyncMock()
        monkeypatch.setattr(pred_mod, "fetch_stock_data", fetch_mock)
        monkeypatch.setattr(pred_mod, "get_active_template_info", info_mock)
        monkeypatch.setattr("app.services.llm.chat", llm_mock)

        db = MagicMock()
        execute_result = MagicMock()
        execute_result.scalar_one_or_none.return_value = cached_entry
        db.execute = AsyncMock(return_value=execute_result)
        db.add = MagicMock()
        db.flush = AsyncMock()

        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, db)
        assert resp.data.get("cached") is True
        assert resp.data.get("fallback") is True
        assert not fetch_mock.called, "缓存命中不应调用 fetch_stock_data"
        assert not llm_mock.called, "缓存命中不应调用 LLM"
        assert not db.add.called, "缓存命中不应再次写缓存"
