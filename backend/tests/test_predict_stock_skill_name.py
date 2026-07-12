"""
TDD 测试：predict_stock 响应增加 skill_name

验证 backend/app/routers/prediction.py：
- 新增 get_active_template_info 返回 dict(skill_summary, skill_detail)
- predict_stock 命中模板时 skill_name = info["skill_summary"]
- predict_stock 兜底时 skill_name = "默认兜底模板"
- response_data 包含 "skill_name"
- 读取缓存时用 cached_data.get("skill_name") 兼容旧缓存（无该字段不报错）
"""
import inspect
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.routers import prediction as pred_mod
from app.routers.prediction import (
    DEFAULT_STOCK_PREDICTION_PROMPT,
    StockPredictionRequest,
    predict_stock,
)
from app.models.chat_cache import PredictionCache


# --------------------------------------------------------------------------
# 一、get_active_template_info 函数规范
# --------------------------------------------------------------------------

class TestGetActiveTemplateInfoExists:
    """get_active_template_info 函数存在性与导出"""

    def test_function_exists_in_assembler(self):
        from app.services.data_engine import assembler
        assert hasattr(assembler, "get_active_template_info"), (
            "assembler 应定义 get_active_template_info"
        )

    def test_function_exported_from_data_engine(self):
        from app.services.data_engine import get_active_template_info
        assert callable(get_active_template_info)

    def test_function_exported_in___all__(self):
        from app.services.data_engine import __all__
        assert "get_active_template_info" in __all__

    def test_function_is_async(self):
        from app.services.data_engine import assembler
        assert inspect.iscoroutinefunction(assembler.get_active_template_info), (
            "get_active_template_info 应为 async 函数"
        )


class TestGetActiveTemplateInfoBehavior:
    """get_active_template_info 动态行为"""

    @pytest.mark.asyncio
    async def test_returns_dict_when_row_exists(self):
        from app.services.data_engine import get_active_template_info
        db = MagicMock()
        row = MagicMock()
        row.fetchone.return_value = ("个股预测摘要", "详细模板内容")
        db.execute = AsyncMock(return_value=row)

        result = await get_active_template_info(db, "stock_prediction_tomorrow")
        assert isinstance(result, dict)
        assert result["skill_summary"] == "个股预测摘要"
        assert result["skill_detail"] == "详细模板内容"

    @pytest.mark.asyncio
    async def test_returns_none_when_no_row(self):
        from app.services.data_engine import get_active_template_info
        db = MagicMock()
        row = MagicMock()
        row.fetchone.return_value = None
        db.execute = AsyncMock(return_value=row)

        result = await get_active_template_info(db, "stock_prediction_tomorrow")
        assert result is None

    @pytest.mark.asyncio
    async def test_selects_skill_summary_and_skill_detail(self):
        """SQL 应同时查询 skill_summary 和 skill_detail"""
        from app.services.data_engine import assembler
        source = inspect.getsource(assembler.get_active_template_info)
        assert "skill_summary" in source
        assert "skill_detail" in source


# --------------------------------------------------------------------------
# 二、predict_stock 源码层面使用 get_active_template_info
# --------------------------------------------------------------------------

class TestPredictStockSourceCodeUsesInfo:
    """源码静态分析：predict_stock 使用 get_active_template_info"""

    def test_predict_stock_uses_get_active_template_info(self):
        source = inspect.getsource(predict_stock)
        assert "get_active_template_info" in source, (
            "predict_stock 应使用 get_active_template_info"
        )

    def test_predict_stock_has_skill_name_in_response(self):
        source = inspect.getsource(predict_stock)
        assert '"skill_name"' in source or "'skill_name'" in source, (
            "predict_stock 的 response_data 应包含 skill_name"
        )

    def test_predict_stock_has_default_skill_name_constant(self):
        source = inspect.getsource(predict_stock)
        assert "默认兜底模板" in source, (
            "predict_stock 兜底时应设置 skill_name = '默认兜底模板'"
        )

    def test_predict_stock_uses_cached_get_for_skill_name(self):
        """缓存命中时应使用 cached_data.get('skill_name') 兼容旧缓存"""
        source = inspect.getsource(predict_stock)
        assert 'cached_data.get("skill_name")' in source or (
            "cached_data.get('skill_name')" in source
        ), "缓存命中时应使用 .get('skill_name') 兼容旧缓存"


# --------------------------------------------------------------------------
# 三、predict_stock 动态行为：模板命中时 skill_name
# --------------------------------------------------------------------------

@pytest.fixture
def with_template_info_env(monkeypatch):
    """mock 依赖：模板命中，返回 info dict"""
    monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key")

    fetch_mock = AsyncMock(return_value={
        "structured_data": {"price": 10.0},
        "confidence_label": "高",
        "source_urls": ["http://example.com"],
        "fetch_timestamp": "2026-07-11 10:00:00",
    })
    monkeypatch.setattr(pred_mod, "fetch_stock_data", fetch_mock)

    info_mock = AsyncMock(return_value={
        "skill_summary": "我的个股预测模板",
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


@pytest.fixture
def no_template_info_env(monkeypatch):
    """mock 依赖：模板未命中（info=None），触发兜底"""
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


class TestPredictStockSkillNameWhenTemplateExists:
    """模板命中时 skill_name 行为"""

    @pytest.mark.asyncio
    async def test_skill_name_from_info_summary(self, with_template_info_env):
        """skill_name 应等于 info['skill_summary']"""
        env = with_template_info_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, env["db"])
        assert resp.data.get("skill_name") == "我的个股预测模板"

    @pytest.mark.asyncio
    async def test_skill_detail_used_as_prompt(self, with_template_info_env):
        """info['skill_detail'] 应作为 system prompt 模板"""
        env = with_template_info_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, env["db"])
        system_content = env["llm"].call_args.args[0][0]["content"]
        assert "自定义模板" in system_content

    @pytest.mark.asyncio
    async def test_no_fallback_flag_when_template_exists(self, with_template_info_env):
        """模板命中时不应有 fallback 标记"""
        env = with_template_info_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, env["db"])
        assert resp.data.get("fallback") is not True

    @pytest.mark.asyncio
    async def test_skill_name_written_to_cache(self, with_template_info_env):
        """skill_name 应写入缓存"""
        env = with_template_info_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, env["db"])
        cache_entry = env["db"].add.call_args.args[0]
        assert isinstance(cache_entry, PredictionCache)
        cached_json = cache_entry.response
        cached_dict = json.loads(cached_json)
        assert cached_dict["skill_name"] == "我的个股预测模板"


class TestPredictStockSkillNameWhenFallback:
    """兜底时 skill_name 行为"""

    @pytest.mark.asyncio
    async def test_skill_name_is_default_when_fallback(self, no_template_info_env):
        """兜底时 skill_name 应为 '默认兜底模板'"""
        env = no_template_info_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, env["db"])
        assert resp.data.get("skill_name") == "默认兜底模板"

    @pytest.mark.asyncio
    async def test_skill_detail_is_default_prompt_when_fallback(self, no_template_info_env):
        """兜底时 skill_detail 应为 DEFAULT_STOCK_PREDICTION_PROMPT"""
        env = no_template_info_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, env["db"])
        system_content = env["llm"].call_args.args[0][0]["content"]
        # 默认模板的五模块标识应在 system 内容中
        assert "核心结论" in system_content
        assert "数据依据" in system_content

    @pytest.mark.asyncio
    async def test_fallback_flag_still_present(self, no_template_info_env):
        """兜底时 fallback 标记仍应为 True"""
        env = no_template_info_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, env["db"])
        assert resp.data.get("fallback") is True

    @pytest.mark.asyncio
    async def test_default_skill_name_written_to_cache(self, no_template_info_env):
        """兜底时 skill_name='默认兜底模板' 应写入缓存"""
        env = no_template_info_env
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, env["db"])
        cache_entry = env["db"].add.call_args.args[0]
        cached_dict = json.loads(cache_entry.response)
        assert cached_dict["skill_name"] == "默认兜底模板"

    @pytest.mark.asyncio
    async def test_default_skill_name_for_all_horizons(self, no_template_info_env):
        """三个时段兜底都应有 skill_name"""
        env = no_template_info_env
        for horizon in ["tomorrow", "week", "1m"]:
            env["db"].reset_mock()
            body = StockPredictionRequest(code="600519", horizon=horizon)
            resp = await predict_stock(body, env["db"])
            assert resp.data.get("skill_name") == "默认兜底模板", (
                f"时段 {horizon} 兜底 skill_name 应为 '默认兜底模板'"
            )


# --------------------------------------------------------------------------
# 四、缓存命中时 skill_name 兼容性
# --------------------------------------------------------------------------

class TestPredictStockCacheSkillNameCompat:
    """缓存命中时 skill_name 兼容性"""

    @pytest.mark.asyncio
    async def test_cache_hit_with_skill_name(self, monkeypatch):
        """新缓存（含 skill_name）命中时返回缓存中的 skill_name"""
        monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key")

        cached_entry = MagicMock()
        cached_entry.response = json.dumps({
            "content": "旧报告",
            "confidence": "高",
            "skill_name": "缓存的模板名",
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
        assert resp.data.get("skill_name") == "缓存的模板名"
        assert not info_mock.called, "缓存命中不应调用 get_active_template_info"
        assert not llm_mock.called, "缓存命中不应调用 LLM"

    @pytest.mark.asyncio
    async def test_cache_hit_without_skill_name_old_cache(self, monkeypatch):
        """旧缓存（无 skill_name）命中时不报错，返回 None"""
        monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key")

        cached_entry = MagicMock()
        cached_entry.response = json.dumps({
            "content": "旧报告",
            "confidence": "高",
            # 故意不含 skill_name，模拟旧缓存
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
        # 不应抛异常
        resp = await predict_stock(body, db)
        assert resp.data.get("cached") is True
        # 旧缓存无 skill_name，应返回 None 而非 KeyError
        assert resp.data.get("skill_name") is None
