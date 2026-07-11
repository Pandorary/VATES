"""TDD 测试：验证前端 AIPrediction.tsx 兜底提示横幅已实现。

任务：
- 新增 fallbackMsg state（string，默认空串）
- selectStockHorizon 请求前 setFallbackMsg("")，响应后检测 data.fallback
- 从 lucide-react 导入 AlertTriangle 图标
- 置信度徽章上方渲染条件横幅（仅 fallbackMsg 非空时显示）
- triggerIndustryPrediction 不处理兜底
"""

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
AI_PREDICTION_TSX = PROJECT_ROOT / 'frontend' / 'src' / 'pages' / 'AIPrediction.tsx'


def _read_file(path: Path) -> str:
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


class TestFallbackMsgState:
    """fallbackMsg state 声明"""

    def test_fallback_msg_state_declared(self):
        """应声明 fallbackMsg state，默认空串"""
        content = _read_file(AI_PREDICTION_TSX)
        match = re.search(
            r'const\s*\[fallbackMsg,\s*setFallbackMsg\]\s*=\s*useState\(\s*""\s*\)',
            content,
        )
        assert match, '未找到 fallbackMsg state 声明（默认空串）'

    def test_fallback_msg_state_in_component(self):
        """fallbackMsg state 应在 AIPrediction 组件函数体内声明"""
        content = _read_file(AI_PREDICTION_TSX)
        # 确保 state 声明在 const AIPrediction = () => { 之后
        comp_start = content.find('const AIPrediction = () => {')
        assert comp_start != -1, 'AIPrediction 组件未找到'
        state_decl = content.find('fallbackMsg', comp_start)
        assert state_decl != -1, 'fallbackMsg 未在组件内声明'


class TestAlertTriangleImport:
    """AlertTriangle 图标导入"""

    def test_alert_triangle_imported_from_lucide(self):
        """AlertTriangle 应从 lucide-react 导入"""
        content = _read_file(AI_PREDICTION_TSX)
        # 在 lucide-react import 块中
        lucide_block = re.search(
            r'import\s*\{[^}]*\}\s*from\s*"lucide-react"',
            content,
        )
        assert lucide_block, 'lucide-react import 块未找到'
        assert 'AlertTriangle' in lucide_block.group(0), (
            'AlertTriangle 未在 lucide-react import 块中'
        )


class TestSelectStockHorizonFallbackLogic:
    """selectStockHorizon 函数中的兜底逻辑"""

    def test_set_fallback_msg_empty_before_request(self):
        """请求前应 setFallbackMsg("")"""
        content = _read_file(AI_PREDICTION_TSX)
        func_start = content.find('async function selectStockHorizon')
        assert func_start != -1, 'selectStockHorizon 函数未找到'
        func_body = content[func_start:content.find('async function triggerIndustryPrediction')]
        assert 'setFallbackMsg("")' in func_body, (
            'selectStockHorizon 中未在请求前 setFallbackMsg("")'
        )

    def test_set_fallback_msg_empty_before_predict_call(self):
        """setFallbackMsg("") 应在 predictStock 调用之前"""
        content = _read_file(AI_PREDICTION_TSX)
        func_start = content.find('async function selectStockHorizon')
        func_body = content[func_start:content.find('async function triggerIndustryPrediction')]
        empty_pos = func_body.find('setFallbackMsg("")')
        predict_pos = func_body.find('predictStock(')
        assert empty_pos != -1 and predict_pos != -1, (
            'setFallbackMsg("") 或 predictStock 调用未找到'
        )
        assert empty_pos < predict_pos, (
            'setFallbackMsg("") 应在 predictStock 调用之前'
        )

    def test_data_fallback_check_present(self):
        """响应后应检测 data.fallback"""
        content = _read_file(AI_PREDICTION_TSX)
        func_start = content.find('async function selectStockHorizon')
        func_body = content[func_start:content.find('async function triggerIndustryPrediction')]
        assert 'data.fallback' in func_body, (
            'selectStockHorizon 中未检测 data.fallback'
        )

    def test_set_fallback_msg_from_response(self):
        """data.fallback 为 true 时应 setFallbackMsg(data.fallback_message)"""
        content = _read_file(AI_PREDICTION_TSX)
        func_start = content.find('async function selectStockHorizon')
        func_body = content[func_start:content.find('async function triggerIndustryPrediction')]
        assert 'data.fallback_message' in func_body, (
            'selectStockHorizon 中未使用 data.fallback_message'
        )
        # 应存在条件判断
        pattern = r'data\.fallback\b.*?setFallbackMsg\(data\.fallback_message\)'
        assert re.search(pattern, func_body, re.DOTALL), (
            '未找到 "data.fallback 为 true 时 setFallbackMsg(data.fallback_message)" 的条件逻辑'
        )


class TestFallbackBannerRendering:
    """兜底提示横幅渲染"""

    def test_banner_uses_alert_triangle_icon(self):
        """横幅应使用 AlertTriangle 图标"""
        content = _read_file(AI_PREDICTION_TSX)
        # AlertTriangle 应在 JSX 中被使用（作为组件 <AlertTriangle）
        assert '<AlertTriangle' in content, '横幅未使用 AlertTriangle 图标组件'

    def test_banner_has_amber_styles(self):
        """横幅应包含指定的 amber 样式类"""
        content = _read_file(AI_PREDICTION_TSX)
        for cls in ['bg-amber-50', 'border-amber-200', 'text-amber-700']:
            assert cls in content, f'横幅缺少样式类: {cls}'

    def test_banner_has_layout_classes(self):
        """横幅应包含布局类 rounded-lg px-4 py-3 text-sm"""
        content = _read_file(AI_PREDICTION_TSX)
        for cls in ['rounded-lg', 'px-4', 'py-3', 'text-sm']:
            assert cls in content, f'横幅缺少布局类: {cls}'

    def test_banner_displays_fallback_msg(self):
        """横幅文案应使用 fallbackMsg"""
        content = _read_file(AI_PREDICTION_TSX)
        # 横幅中应渲染 {fallbackMsg}
        assert '{fallbackMsg}' in content, '横幅未渲染 fallbackMsg 文案'

    def test_banner_conditional_render(self):
        """横幅应条件渲染（仅 fallbackMsg 非空时）"""
        content = _read_file(AI_PREDICTION_TSX)
        # 应存在 fallbackMsg && 或 fallbackMsg ? 形式的条件渲染
        pattern = r'\{fallbackMsg\s*&&\s*[\(<]'
        alt_pattern = r'\{fallbackMsg\s*\?\s*[\(<]'
        assert re.search(pattern, content) or re.search(alt_pattern, content), (
            '横幅未条件渲染（未找到 fallbackMsg && (...) 形式）'
        )

    def test_banner_above_confidence_badge(self):
        """横幅应在置信度徽章区域上方"""
        content = _read_file(AI_PREDICTION_TSX)
        # 找到 fallbackMsg 横幅位置和置信度徽章位置
        banner_pos = content.find('fallbackMsg')
        # 置信度徽章区域以 confidence && 标识
        badge_pos = content.find('{confidence &&')
        assert banner_pos != -1 and badge_pos != -1, (
            '横幅或置信度徽章未找到'
        )
        assert banner_pos < badge_pos, '横幅应在置信度徽章上方'


class TestIndustryPredictionNoFallback:
    """triggerIndustryPrediction 不处理兜底"""

    def test_industry_prediction_has_no_fallback_logic(self):
        """triggerIndustryPrediction 中不应包含 fallback 相关逻辑"""
        content = _read_file(AI_PREDICTION_TSX)
        func_start = content.find('async function triggerIndustryPrediction')
        assert func_start != -1, 'triggerIndustryPrediction 函数未找到'
        # 函数体到 handleSave 或下一个 async function
        func_end = content.find('async function handleSave')
        func_body = content[func_start:func_end]
        assert 'setFallbackMsg' not in func_body, (
            'triggerIndustryPrediction 不应处理 fallback'
        )
        assert 'data.fallback' not in func_body, (
            'triggerIndustryPrediction 不应检测 data.fallback'
        )
