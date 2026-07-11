"""TDD 测试：验证搜索流程透传并展示兜底提示。

涉及 3 个文件：
1. frontend/src/pages/search/shared.ts - PredResult 接口新增 fallback?/fallbackMessage? 字段
2. frontend/src/pages/SearchPredicting.tsx - 构造 PredResult 时透传 fallback / fallback_message
3. frontend/src/pages/SearchResult.tsx - 解构 fallbackMessage，置信度区域上方渲染 amber 横幅
"""

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SHARED_TS = PROJECT_ROOT / 'frontend' / 'src' / 'pages' / 'search' / 'shared.ts'
SEARCH_PREDICTING_TSX = PROJECT_ROOT / 'frontend' / 'src' / 'pages' / 'SearchPredicting.tsx'
SEARCH_RESULT_TSX = PROJECT_ROOT / 'frontend' / 'src' / 'pages' / 'SearchResult.tsx'


def _read_file(path: Path) -> str:
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


# ============================================================
# 1. shared.ts - PredResult 接口
# ============================================================

class TestPredResultInterface:
    """PredResult 接口应新增 fallback 和 fallbackMessage 可选字段"""

    def test_pred_result_has_fallback_field(self):
        """PredResult 应包含 fallback 字段"""
        content = _read_file(SHARED_TS)
        # 在 PredResult 接口块内查找
        iface = re.search(r'export interface PredResult \{([^}]*)\}', content, re.DOTALL)
        assert iface, 'PredResult 接口未找到'
        body = iface.group(1)
        assert re.search(r'fallback\s*\?\s*:\s*boolean', body), (
            'PredResult 缺少 fallback?: boolean 字段'
        )

    def test_pred_result_has_fallback_message_field(self):
        """PredResult 应包含 fallbackMessage 字段"""
        content = _read_file(SHARED_TS)
        iface = re.search(r'export interface PredResult \{([^}]*)\}', content, re.DOTALL)
        assert iface, 'PredResult 接口未找到'
        body = iface.group(1)
        assert re.search(r'fallbackMessage\s*\?\s*:\s*string', body), (
            'PredResult 缺少 fallbackMessage?: string 字段'
        )

    def test_pred_result_fields_optional(self):
        """两个新字段必须是可选的（带 ?）"""
        content = _read_file(SHARED_TS)
        iface = re.search(r'export interface PredResult \{([^}]*)\}', content, re.DOTALL)
        assert iface, 'PredResult 接口未找到'
        body = iface.group(1)
        # 不应出现必填形式 fallback: boolean（无 ?）
        # 必须是 fallback?: boolean
        assert 'fallback?:' in body, 'fallback 字段应为可选（fallback?:）'
        assert 'fallbackMessage?:' in body, 'fallbackMessage 字段应为可选（fallbackMessage?:）'

    def test_existing_fields_preserved(self):
        """原有字段不应丢失"""
        content = _read_file(SHARED_TS)
        iface = re.search(r'export interface PredResult \{([^}]*)\}', content, re.DOTALL)
        assert iface, 'PredResult 接口未找到'
        body = iface.group(1)
        for field in ['classifyType', 'classifyName', 'selectedHorizon',
                      'predContent', 'predConfidence', 'predDataSnapshot']:
            assert field in body, f'原有字段 {field} 丢失'


# ============================================================
# 2. SearchPredicting.tsx - 透传 fallback
# ============================================================

class TestSearchPredictingPassthrough:
    """SearchPredicting 构造 PredResult 时应透传 fallback 字段"""

    def test_pred_result_includes_fallback(self):
        """构造 PredResult 对象时应包含 fallback: data.fallback"""
        content = _read_file(SEARCH_PREDICTING_TSX)
        # 找到构造 PredResult 的对象字面量
        obj = re.search(r'const result:\s*PredResult\s*=\s*\{([^}]*)\}', content, re.DOTALL)
        assert obj, '未找到 const result: PredResult = {...} 构造'
        body = obj.group(1)
        assert re.search(r'fallback\s*:\s*data\.fallback\b', body), (
            'PredResult 构造未透传 fallback: data.fallback'
        )

    def test_pred_result_includes_fallback_message(self):
        """构造 PredResult 对象时应包含 fallbackMessage: data.fallback_message"""
        content = _read_file(SEARCH_PREDICTING_TSX)
        obj = re.search(r'const result:\s*PredResult\s*=\s*\{([^}]*)\}', content, re.DOTALL)
        assert obj, '未找到 const result: PredResult = {...} 构造'
        body = obj.group(1)
        assert re.search(r'fallbackMessage\s*:\s*data\.fallback_message\b', body), (
            'PredResult 构造未透传 fallbackMessage: data.fallback_message'
        )

    def test_existing_fields_preserved_in_result(self):
        """构造对象中原有字段不应丢失"""
        content = _read_file(SEARCH_PREDICTING_TSX)
        obj = re.search(r'const result:\s*PredResult\s*=\s*\{([^}]*)\}', content, re.DOTALL)
        assert obj, '未找到 const result: PredResult = {...} 构造'
        body = obj.group(1)
        for field in ['classifyType', 'classifyName', 'selectedHorizon',
                      'predContent', 'predConfidence', 'predDataSnapshot']:
            assert field in body, f'构造对象中原有字段 {field} 丢失'


# ============================================================
# 3. SearchResult.tsx - 渲染 amber 横幅
# ============================================================

class TestSearchResultDestructure:
    """SearchResult 应从 result 解构 fallbackMessage"""

    def test_fallback_message_destructured(self):
        """应从 result 解构 fallbackMessage"""
        content = _read_file(SEARCH_RESULT_TSX)
        # 在解构块中查找 fallbackMessage
        destructure = re.search(r'const\s*\{([^}]*)\}\s*=\s*result', content, re.DOTALL)
        assert destructure, '未找到 const {...} = result 解构'
        body = destructure.group(1)
        assert 'fallbackMessage' in body, '未从 result 解构 fallbackMessage'


class TestSearchResultBanner:
    """SearchResult 应渲染 amber 横幅"""

    def test_alert_triangle_imported(self):
        """AlertTriangle 应从 lucide-react 导入"""
        content = _read_file(SEARCH_RESULT_TSX)
        lucide_block = re.search(r'from\s*"lucide-react"', content)
        assert lucide_block, 'lucide-react import 未找到'
        # 在 lucide-react import 行中查找 AlertTriangle
        # 查找包含 lucide-react 的 import 语句（可能多行）
        import_match = re.search(
            r'import\s*\{([^}]*)\}\s*from\s*"lucide-react"',
            content,
            re.DOTALL,
        )
        assert import_match, 'lucide-react import 块未找到'
        assert 'AlertTriangle' in import_match.group(1), (
            'AlertTriangle 未在 lucide-react import 块中'
        )

    def test_banner_has_amber_styles(self):
        """横幅应包含 amber 样式类"""
        content = _read_file(SEARCH_RESULT_TSX)
        for cls in ['bg-amber-50', 'border-amber-200', 'text-amber-700']:
            assert cls in content, f'横幅缺少样式类: {cls}'

    def test_banner_has_layout_classes(self):
        """横幅应包含布局类"""
        content = _read_file(SEARCH_RESULT_TSX)
        for cls in ['rounded-lg', 'px-4', 'py-3', 'text-sm']:
            assert cls in content, f'横幅缺少布局类: {cls}'

    def test_banner_uses_alert_triangle_icon(self):
        """横幅应使用 AlertTriangle 图标组件"""
        content = _read_file(SEARCH_RESULT_TSX)
        assert '<AlertTriangle' in content, '横幅未使用 <AlertTriangle> 图标组件'

    def test_banner_displays_fallback_message(self):
        """横幅文案应使用 {fallbackMessage}"""
        content = _read_file(SEARCH_RESULT_TSX)
        assert '{fallbackMessage}' in content, '横幅未渲染 {fallbackMessage} 文案'

    def test_banner_conditional_render(self):
        """横幅应条件渲染（仅 fallbackMessage 非空时）"""
        content = _read_file(SEARCH_RESULT_TSX)
        # 应存在 fallbackMessage && (...) 或 fallbackMessage ? (...) 形式
        pattern_and = r'\{fallbackMessage\s*&&\s*[\(<]'
        pattern_ternary = r'\{fallbackMessage\s*\?\s*[\(<]'
        assert re.search(pattern_and, content) or re.search(pattern_ternary, content), (
            '横幅未条件渲染（未找到 fallbackMessage && (...) 或 fallbackMessage ? (...) 形式）'
        )

    def test_banner_above_confidence_badge(self):
        """横幅应在置信度区域上方"""
        content = _read_file(SEARCH_RESULT_TSX)
        # 横幅位置（fallbackMessage 在 JSX 中的渲染）
        banner_pos = content.find('{fallbackMessage')
        # 置信度区域：predConfidence && 形式
        confidence_pos = content.find('{predConfidence &&')
        assert banner_pos != -1, '横幅未找到'
        assert confidence_pos != -1, '置信度区域未找到'
        assert banner_pos < confidence_pos, '横幅应在置信度区域上方'

    def test_banner_amber_styles_in_same_block(self):
        """amber 样式类应出现在同一个横幅块中（与 AlertTriangle 同一块）"""
        content = _read_file(SEARCH_RESULT_TSX)
        # 找到包含 AlertTriangle 的横幅块
        alert_pos = content.find('<AlertTriangle')
        assert alert_pos != -1, '<AlertTriangle> 未找到'
        # 向前回溯找到横幅开始（bg-amber-50 应在 AlertTriangle 之前不远）
        # 取 AlertTriangle 前 200 字符窗口
        window_before = content[max(0, alert_pos - 200):alert_pos]
        assert 'bg-amber-50' in window_before, (
            'bg-amber-50 未出现在 AlertTriangle 同一横幅块中'
        )
        assert 'border-amber-200' in window_before, (
            'border-amber-200 未出现在 AlertTriangle 同一横幅块中'
        )
