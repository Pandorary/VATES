"""
TDD 测试：验证产品说明书中「未来3个月」个股预测周期相关描述已完整移除。
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PRODUCT_MANUAL = PROJECT_ROOT / "docs" / "产品说明书.md"


def _read_manual() -> str:
    with open(PRODUCT_MANUAL, "r", encoding="utf-8") as f:
        return f.read()


class TestCoreCapabilityDescription:
    def test_four_fixed_periods_phrase_removed(self):
        content = _read_manual()
        assert "四个固定周期" not in content

    def test_three_fixed_periods_phrase_present(self):
        content = _read_manual()
        assert "三个固定周期" in content


class TestPredictionPeriodList:
    def test_3m_period_list_entry_removed(self):
        content = _read_manual()
        assert "未来3个月预测（约60个交易日）" not in content

    def test_four_categories_replaced_by_three(self):
        content = _read_manual()
        assert "四类固定预测周期" not in content
        assert "三类固定预测周期" in content

    def test_remaining_periods_present(self):
        content = _read_manual()
        assert "下一交易日预测" in content
        assert "未来5个交易日预测" in content
        assert "未来1个月预测（约20个交易日）" in content


class TestPromptMappingTable:
    def test_3m_prompt_mapping_removed(self):
        content = _read_manual()
        assert "个股预测-3个月" not in content

    def test_remaining_prompt_mappings_present(self):
        content = _read_manual()
        assert "个股预测-下一交易日" in content
        assert "个股预测-一周" in content
        assert "个股预测-1个月" in content


class TestReviewRulesTable:
    def test_3m_review_row_removed(self):
        content = _read_manual()
        assert "每月一次+期末终评" not in content

    def test_remaining_review_rows_present(self):
        content = _read_manual()
        assert "下一交易日收盘后" in content
        assert "5个交易日全部结束后" in content
        assert "月末一次" in content


class TestScenarioClassificationTable:
    def test_stock_review_3m_label_removed(self):
        content = _read_manual()
        assert "个股复盘-3个月" not in content

    def test_remaining_prediction_scenes_present(self):
        content = _read_manual()
        assert "个股预测-下一交易日" in content
        assert "个股预测-一周" in content
        assert "个股预测-1个月" in content

    def test_remaining_review_scenes_present(self):
        content = _read_manual()
        assert "个股复盘-下一交易日" in content
        assert "个股复盘-一周" in content
        assert "个股复盘-1个月" in content
        assert "行业复盘校验" in content


class TestTimeCaliberDefinition:
    def test_stock_3m_time_caliber_removed(self):
        content = _read_manual()
        assert "未来3个月：约60个交易日" not in content

    def test_stock_remaining_time_calibers_present(self):
        content = _read_manual()
        assert "下一交易日：最近一个未来交易日" in content
        assert "未来5个交易日：从次日起连续5个交易日" in content
        assert "未来1个月：约20个交易日" in content

    def test_industry_short_term_preserved(self):
        content = _read_manual()
        assert "短期：1-3个自然月" in content
        assert "长期：6个自然月以上" in content
