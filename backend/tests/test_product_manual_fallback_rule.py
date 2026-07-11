"""
TDD 测试：验证产品说明书「异常兜底规则」已区分个股预测兜底与其他场景终止请求。

任务：docs/产品说明书.md
- 5.5 节「异常兜底规则」补充个股预测场景兜底规则
- 第七章异常场景处理表「无已激活的提示词模板」行区分个股预测与其他场景
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PRODUCT_MANUAL = PROJECT_ROOT / "docs" / "产品说明书.md"


def _read_manual() -> str:
    with open(PRODUCT_MANUAL, "r", encoding="utf-8") as f:
        return f.read()


class TestSection55FallbackRule:
    """5.5 节「异常兜底规则」差异化兜底"""

    def test_stock_prediction_scenes_listed(self):
        """5.5 节应列出三个个股预测场景键"""
        content = _read_manual()
        assert "stock_prediction_tomorrow" in content
        assert "stock_prediction_week" in content
        assert "stock_prediction_1m" in content

    def test_builtin_default_fallback_template_mentioned(self):
        """5.5 节应提及内置默认兜底模板"""
        content = _read_manual()
        assert "内置默认兜底模板" in content

    def test_fallback_status_in_response_mentioned(self):
        """5.5 节应提及响应中标注 fallback 状态"""
        content = _read_manual()
        assert "fallback" in content

    def test_frontend_fallback_prompt_text_present(self):
        """5.5 节应包含前端兜底提示文案"""
        content = _read_manual()
        assert "AI模板未配置，请联系管理员。当前使用默认兜底模板进行预测分析" in content

    def test_stock_prediction_does_not_terminate(self):
        """5.5 节应说明个股预测场景不终止请求"""
        content = _read_manual()
        assert "不终止" in content or "继续生成预测" in content

    def test_other_scenes_still_terminate(self):
        """5.5 节应说明其他场景（行业预测/复盘等）仍终止请求"""
        content = _read_manual()
        assert "行业预测" in content
        assert "终止" in content

    def test_old_unified_terminate_rule_removed(self):
        """旧的统一终止描述应被移除"""
        content = _read_manual()
        assert "触发统一提示" not in content


class TestChapter7ExceptionTable:
    """第七章异常场景处理表「无已激活的提示词模板」行"""

    def test_no_active_template_row_present(self):
        """表中应保留「无已激活的提示词模板」行"""
        content = _read_manual()
        assert "无已激活的提示词模板" in content

    def test_row_distinguishes_stock_prediction_fallback(self):
        """该行应区分个股预测场景使用兜底模板"""
        content = _read_manual()
        assert "默认兜底模板" in content
        assert "fallback" in content

    def test_row_distinguishes_other_scenarios_terminate(self):
        """该行应区分其他场景终止请求"""
        content = _read_manual()
        # 表中应出现"终止请求"描述其他场景
        assert "终止请求" in content or "终止本次" in content

    def test_row_mentions_other_scenes_explicitly(self):
        """该行应显式列出其他场景（行业预测、复盘等）"""
        content = _read_manual()
        assert "行业预测" in content
        assert "复盘" in content
