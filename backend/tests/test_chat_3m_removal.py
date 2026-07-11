"""
TDD 测试：验证 chat.py 中 SCENES 列表和 SCENE_LABELS 字典的 3m 相关场景已删除。
"""
from app.routers.chat import SCENES, SCENE_LABELS


class TestScenesRemove3m:
    def test_stock_prediction_3m_not_in_scenes(self):
        assert "stock_prediction_3m" not in SCENES

    def test_stock_review_3m_not_in_scenes(self):
        assert "stock_review_3m" not in SCENES

    def test_remaining_prediction_scenes_present(self):
        assert "stock_prediction_tomorrow" in SCENES
        assert "stock_prediction_week" in SCENES
        assert "stock_prediction_1m" in SCENES

    def test_remaining_review_scenes_present(self):
        assert "stock_review_tomorrow" in SCENES
        assert "stock_review_week" in SCENES
        assert "stock_review_1m" in SCENES

    def test_other_scenes_preserved(self):
        assert "content_classify" in SCENES
        assert "data_extraction" in SCENES
        assert "industry_analysis" in SCENES
        assert "industry_review" in SCENES
        assert "position_diagnosis" in SCENES
        assert "position_review" in SCENES

    def test_scenes_count_is_twelve(self):
        assert len(SCENES) == 12

    def test_scenes_unique(self):
        assert len(SCENES) == len(set(SCENES))


class TestSceneLabelsRemove3m:
    def test_stock_prediction_3m_key_removed(self):
        assert "stock_prediction_3m" not in SCENE_LABELS

    def test_stock_review_3m_key_removed(self):
        assert "stock_review_3m" not in SCENE_LABELS

    def test_remaining_prediction_labels_present(self):
        assert SCENE_LABELS["stock_prediction_tomorrow"] == "个股预测-下一交易日"
        assert SCENE_LABELS["stock_prediction_week"] == "个股预测-一周"
        assert SCENE_LABELS["stock_prediction_1m"] == "个股预测-1个月"

    def test_remaining_review_labels_present(self):
        assert SCENE_LABELS["stock_review_tomorrow"] == "个股复盘-下一交易日"
        assert SCENE_LABELS["stock_review_week"] == "个股复盘-一周"
        assert SCENE_LABELS["stock_review_1m"] == "个股复盘-1个月"

    def test_other_labels_preserved(self):
        assert SCENE_LABELS["content_classify"] == "内容智能分类"
        assert SCENE_LABELS["data_extraction"] == "数据提取与校验"
        assert SCENE_LABELS["industry_analysis"] == "行业研判"
        assert SCENE_LABELS["industry_review"] == "行业复盘校验"
        assert SCENE_LABELS["position_diagnosis"] == "持仓智能诊断"
        assert SCENE_LABELS["position_review"] == "持仓复盘校验"

    def test_scene_labels_count_is_twelve(self):
        assert len(SCENE_LABELS) == 12


class TestScenesAndLabelsConsistency:
    def test_every_scene_has_label(self):
        for scene in SCENES:
            assert scene in SCENE_LABELS, f"scene '{scene}' 缺少 label"

    def test_every_label_key_in_scenes(self):
        for key in SCENE_LABELS:
            assert key in SCENES, f"label key '{key}' 不在 SCENES 中"

    def test_no_3m_value_in_labels(self):
        for value in SCENE_LABELS.values():
            assert "3个月" not in value
