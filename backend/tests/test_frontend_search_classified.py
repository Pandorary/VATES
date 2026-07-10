"""TDD 测试：验证前端 SearchClassified.tsx 网格列数与 horizons 数组项数一致"""

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SHARED_TS = PROJECT_ROOT / 'frontend' / 'src' / 'pages' / 'search' / 'shared.ts'
SEARCH_CLASSIFIED_TSX = PROJECT_ROOT / 'frontend' / 'src' / 'pages' / 'SearchClassified.tsx'


def _read_file(path: Path) -> str:
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def _count_horizon_entries(content: str) -> int:
    match = re.search(r'export const horizons: Horizon\[\] = \[(.*?)\];', content, re.DOTALL)
    if not match:
        return -1
    array_body = match.group(1)
    return len(re.findall(r'\{\s*key:', array_body))


def test_horizons_has_3_entries():
    content = _read_file(SHARED_TS)
    count = _count_horizon_entries(content)
    assert count == 3, f'horizons array should have 3 entries, got {count}'


def test_grid_uses_cols_3():
    content = _read_file(SEARCH_CLASSIFIED_TSX)
    assert 'grid-cols-3' in content, 'SearchClassified.tsx should contain grid-cols-3'
    assert 'grid-cols-4' not in content, 'SearchClassified.tsx should NOT contain grid-cols-4'


def test_horizons_keys_match():
    content = _read_file(SHARED_TS)
    keys = re.findall(r'key:\s*"(\w+)"', content)
    assert keys == ['tomorrow', 'week', '1m'], f'horizons keys should be [tomorrow, week, 1m], got {keys}'
