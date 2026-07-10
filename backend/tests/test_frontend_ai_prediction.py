"""TDD 测试：验证前端 AIPrediction.tsx 中 3m 时段选项已删除，时段选择网格调整为 3 列"""

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
AI_PREDICTION_TSX = PROJECT_ROOT / 'frontend' / 'src' / 'pages' / 'AIPrediction.tsx'


def _read_file(path: Path) -> str:
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def _extract_horizons(content: str) -> list[dict]:
    """从 horizons 数组中提取所有条目的 key/label/icon"""
    match = re.search(r'const horizons: Horizon\[\] = \[(.*?)\];', content, re.DOTALL)
    assert match, 'horizons 数组未找到'
    body = match.group(1)
    entries = []
    for m in re.finditer(
        r'\{\s*key:\s*"(\w+)"\s*,\s*label:\s*"([^"]+)"\s*,\s*icon:\s*(\w+)',
        body,
    ):
        entries.append({'key': m.group(1), 'label': m.group(2), 'icon': m.group(3)})
    return entries


class TestTelescopeImportRemoved:
    def test_telescope_not_in_file(self):
        """Telescope 仅 3m 使用，删除 3m 后应从文件中完全移除"""
        content = _read_file(AI_PREDICTION_TSX)
        assert 'Telescope' not in content, 'Telescope 应从文件中完全移除'

    def test_other_icons_still_imported(self):
        """其余时段图标应保持不变"""
        content = _read_file(AI_PREDICTION_TSX)
        for icon in ['Clock', 'CalendarDays', 'CalendarRange']:
            assert icon in content, f'{icon} 应仍然被导入和使用'


class TestHorizonsArray:
    def test_horizons_has_3_entries(self):
        content = _read_file(AI_PREDICTION_TSX)
        entries = _extract_horizons(content)
        assert len(entries) == 3, f'horizons 应有 3 项，实际 {len(entries)} 项'

    def test_3m_key_removed(self):
        content = _read_file(AI_PREDICTION_TSX)
        entries = _extract_horizons(content)
        keys = [e['key'] for e in entries]
        assert '3m' not in keys, '3m key 应从 horizons 中删除'

    def test_horizons_keys_match(self):
        content = _read_file(AI_PREDICTION_TSX)
        entries = _extract_horizons(content)
        keys = [e['key'] for e in entries]
        assert keys == ['tomorrow', 'week', '1m'], (
            f'horizons keys 应为 [tomorrow, week, 1m]，实际 {keys}'
        )

    def test_3m_label_removed(self):
        content = _read_file(AI_PREDICTION_TSX)
        entries = _extract_horizons(content)
        labels = [e['label'] for e in entries]
        assert '未来3个月' not in labels

    def test_remaining_labels_present(self):
        content = _read_file(AI_PREDICTION_TSX)
        entries = _extract_horizons(content)
        labels = [e['label'] for e in entries]
        assert '下一交易日' in labels
        assert '未来5个交易日' in labels
        assert '未来1个月' in labels

    def test_3m_icon_not_used(self):
        """删除后 horizons 中不应再引用 Telescope 图标"""
        content = _read_file(AI_PREDICTION_TSX)
        entries = _extract_horizons(content)
        icons = [e['icon'] for e in entries]
        assert 'Telescope' not in icons


class TestHorizonGridCols:
    def test_grid_cols_4_removed(self):
        """整个文件不应再包含 grid-cols-4"""
        content = _read_file(AI_PREDICTION_TSX)
        assert 'grid-cols-4' not in content, '不应再包含 grid-cols-4'

    def test_horizon_selection_grid_is_cols_3(self):
        """时段选择网格（紧邻 horizons.map）应为 grid-cols-3"""
        content = _read_file(AI_PREDICTION_TSX)
        pattern = r'<div className="grid grid-cols-(\d) gap-3 mb-6">\s*\{horizons\.map'
        match = re.search(pattern, content)
        assert match, '时段选择网格未找到'
        assert match.group(1) == '3', (
            f'时段选择网格应为 3 列，实际 {match.group(1)} 列'
        )
