"""TDD 测试：验证前端 PromptManager.tsx 中 3m 相关场景选项已删除"""

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PROMPT_MANAGER_TSX = (
    PROJECT_ROOT / 'frontend' / 'src' / 'pages' / 'PromptManager.tsx'
)


def _read_file(path: Path) -> str:
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def _extract_scene_options(content: str) -> list[tuple[str, str]]:
    """从 sceneOptions 数组中提取所有 (label, value) 对"""
    match = re.search(
        r'const sceneOptions = \[(.*?)\];',
        content,
        re.DOTALL,
    )
    assert match, 'sceneOptions 数组未找到'
    body = match.group(1)
    return re.findall(
        r'\{\s*label:\s*"([^"]+)"\s*,\s*value:\s*"([^"]+)"\s*\}',
        body,
    )


class TestSceneOptionsRemove3m:
    def test_stock_prediction_3m_not_in_scene_options(self):
        content = _read_file(PROMPT_MANAGER_TSX)
        options = _extract_scene_options(content)
        values = [v for _, v in options]
        assert 'stock_prediction_3m' not in values, (
            'stock_prediction_3m 应从 sceneOptions 中删除'
        )

    def test_stock_review_3m_not_in_scene_options(self):
        content = _read_file(PROMPT_MANAGER_TSX)
        options = _extract_scene_options(content)
        values = [v for _, v in options]
        assert 'stock_review_3m' not in values, (
            'stock_review_3m 应从 sceneOptions 中删除'
        )

    def test_remaining_prediction_options_present(self):
        content = _read_file(PROMPT_MANAGER_TSX)
        options = _extract_scene_options(content)
        values = [v for _, v in options]
        assert 'stock_prediction_tomorrow' in values
        assert 'stock_prediction_week' in values
        assert 'stock_prediction_1m' in values

    def test_remaining_review_options_present(self):
        content = _read_file(PROMPT_MANAGER_TSX)
        options = _extract_scene_options(content)
        values = [v for _, v in options]
        assert 'stock_review_tomorrow' in values
        assert 'stock_review_week' in values
        assert 'stock_review_1m' in values

    def test_scene_options_count_is_twelve(self):
        """原 14 项删除 2 项后应为 12 项"""
        content = _read_file(PROMPT_MANAGER_TSX)
        options = _extract_scene_options(content)
        assert len(options) == 12, (
            f'sceneOptions 应有 12 项，实际 {len(options)} 项'
        )

    def test_3m_label_not_in_scene_options(self):
        """确认 "个股预测-3个月" 和 "个股复盘-3个月" 标签也已删除"""
        content = _read_file(PROMPT_MANAGER_TSX)
        options = _extract_scene_options(content)
        labels = [lab for lab, _ in options]
        assert '个股预测-3个月' not in labels
        assert '个股复盘-3个月' not in labels

    def test_other_options_unchanged(self):
        """非 3m 选项应保持不变"""
        content = _read_file(PROMPT_MANAGER_TSX)
        options = _extract_scene_options(content)
        expected_remaining = {
            ('内容智能分类', 'content_classify'),
            ('数据提取与校验', 'data_extraction'),
            ('个股预测-下一交易日', 'stock_prediction_tomorrow'),
            ('个股预测-一周', 'stock_prediction_week'),
            ('个股预测-1个月', 'stock_prediction_1m'),
            ('行业研判', 'industry_analysis'),
            ('个股复盘-下一交易日', 'stock_review_tomorrow'),
            ('个股复盘-一周', 'stock_review_week'),
            ('个股复盘-1个月', 'stock_review_1m'),
            ('行业复盘校验', 'industry_review'),
            ('持仓智能诊断', 'position_diagnosis'),
            ('持仓复盘校验', 'position_review'),
        }
        assert set(options) == expected_remaining
