"""
prediction.py 单元测试
验证 3m 时段已从所有字典和字段描述中删除
"""
import inspect

from app.routers.prediction import (
    STOCK_HORIZONS,
    STOCK_HORIZON_LABELS,
    STOCK_REVIEW_SCENES,
    StockPredictionRequest,
)


class TestStockHorizonsRemove3m:
    def test_3m_not_in_stock_horizons(self):
        assert "3m" not in STOCK_HORIZONS

    def test_remaining_horizons_present(self):
        assert "tomorrow" in STOCK_HORIZONS
        assert "week" in STOCK_HORIZONS
        assert "1m" in STOCK_HORIZONS

    def test_horizons_count_is_three(self):
        assert len(STOCK_HORIZONS) == 3

    def test_horizons_values_correct(self):
        assert STOCK_HORIZONS["tomorrow"] == "个股预测-下一交易日"
        assert STOCK_HORIZONS["week"] == "个股预测-一周"
        assert STOCK_HORIZONS["1m"] == "个股预测-1个月"


class TestStockHorizonLabelsRemove3m:
    def test_3m_not_in_stock_horizon_labels(self):
        assert "3m" not in STOCK_HORIZON_LABELS

    def test_remaining_labels_present(self):
        assert "tomorrow" in STOCK_HORIZON_LABELS
        assert "week" in STOCK_HORIZON_LABELS
        assert "1m" in STOCK_HORIZON_LABELS

    def test_labels_count_is_three(self):
        assert len(STOCK_HORIZON_LABELS) == 3

    def test_labels_values_correct(self):
        assert STOCK_HORIZON_LABELS["tomorrow"] == "下一交易日"
        assert STOCK_HORIZON_LABELS["week"] == "未来5个交易日"
        assert STOCK_HORIZON_LABELS["1m"] == "未来1个月（约20个交易日）"


class TestStockReviewScenesRemove3m:
    def test_3m_not_in_stock_review_scenes(self):
        assert "3m" not in STOCK_REVIEW_SCENES

    def test_remaining_scenes_present(self):
        assert "tomorrow" in STOCK_REVIEW_SCENES
        assert "week" in STOCK_REVIEW_SCENES
        assert "1m" in STOCK_REVIEW_SCENES

    def test_scenes_count_is_three(self):
        assert len(STOCK_REVIEW_SCENES) == 3

    def test_scenes_values_correct(self):
        assert STOCK_REVIEW_SCENES["tomorrow"] == "stock_review_tomorrow"
        assert STOCK_REVIEW_SCENES["week"] == "stock_review_week"
        assert STOCK_REVIEW_SCENES["1m"] == "stock_review_1m"


class TestStockPredictionRequestDescription:
    def test_horizon_description_excludes_3m(self):
        field = StockPredictionRequest.model_fields["horizon"]
        description = field.description or ""
        assert "3m" not in description

    def test_horizon_description_contains_remaining_options(self):
        field = StockPredictionRequest.model_fields["horizon"]
        description = field.description or ""
        assert "tomorrow" in description
        assert "week" in description
        assert "1m" in description


class TestPredictionModelComment:
    def test_horizon_comment_excludes_3m(self):
        from app.models.prediction import PredictionRecord

        source = inspect.getsource(PredictionRecord)
        assert "tomorrow/week/1m/3m" not in source
        assert "tomorrow/week/1m（个股）" in source
