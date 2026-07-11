"""集成测试：前后端字段名契约一致性 + 兜底文案全链路一致性。

验证清单对应项：
- 功能验证 3：确认 amber 横幅显示「AI模板未配置，请联系管理员。当前使用默认兜底模板进行预测分析。」
- 边界验证 1：搜索流程中触发兜底，确认 SearchResult 页正确展示横幅

本测试跨模块验证：
1. 后端 prediction.py 返回的 fallback / fallback_message 字段名
   与前端 AIPrediction.tsx / SearchPredicting.tsx 读取的字段名一致
2. 后端 fallback_message 文案 与 产品说明书文档文案 与 前端展示文案 三者一致
3. 前端 PredResult 接口字段名与 SearchPredicting 构造对象字段名一致
4. 前端 SearchResult 解构字段名与 PredResult 接口字段名一致

这是一个真正的集成测试：验证前后端两个独立模块通过字段名契约协作的正确性。
单测只验证各自模块内的行为，无法捕获前后端字段名不一致的契约漂移。
"""
import re
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PREDICTION_PY = PROJECT_ROOT / "backend" / "app" / "routers" / "prediction.py"
AI_PREDICTION_TSX = PROJECT_ROOT / "frontend" / "src" / "pages" / "AIPrediction.tsx"
SHARED_TS = PROJECT_ROOT / "frontend" / "src" / "pages" / "search" / "shared.ts"
SEARCH_PREDICTING_TSX = PROJECT_ROOT / "frontend" / "src" / "pages" / "SearchPredicting.tsx"
SEARCH_RESULT_TSX = PROJECT_ROOT / "frontend" / "src" / "pages" / "SearchResult.tsx"
PRODUCT_MANUAL = PROJECT_ROOT / "docs" / "产品说明书.md"

EXPECTED_FALLBACK_MESSAGE = "AI模板未配置，请联系管理员。当前使用默认兜底模板进行预测分析。"


def _read(path: Path) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


# --------------------------------------------------------------------------
# 一、后端响应字段名 <-> 前端读取字段名 契约一致性
# --------------------------------------------------------------------------

class TestBackendFrontendFieldNameContract:
    """后端返回的 fallback 字段名应与前端读取的字段名严格一致"""

    def test_backend_returns_fallback_field(self):
        """后端 prediction.py 应在 response_data 中写入 'fallback' 字段"""
        source = _read(PREDICTION_PY)
        # 后端写入 response_data["fallback"] = True
        assert re.search(r'response_data\["fallback"\]\s*=\s*True', source), (
            "后端未在 response_data 中写入 'fallback' 字段"
        )

    def test_backend_returns_fallback_message_field(self):
        """后端 prediction.py 应在 response_data 中写入 'fallback_message' 字段"""
        source = _read(PREDICTION_PY)
        assert re.search(r'response_data\["fallback_message"\]\s*=', source), (
            "后端未在 response_data 中写入 'fallback_message' 字段"
        )

    def test_frontend_ai_prediction_reads_fallback(self):
        """前端 AIPrediction.tsx 应读取 data.fallback 字段"""
        source = _read(AI_PREDICTION_TSX)
        assert "data.fallback" in source, (
            "AIPrediction.tsx 未读取 data.fallback 字段（与后端字段名不一致）"
        )

    def test_frontend_ai_prediction_reads_fallback_message(self):
        """前端 AIPrediction.tsx 应读取 data.fallback_message 字段"""
        source = _read(AI_PREDICTION_TSX)
        assert "data.fallback_message" in source, (
            "AIPrediction.tsx 未读取 data.fallback_message 字段（与后端字段名不一致）"
        )

    def test_frontend_search_predicting_reads_fallback(self):
        """前端 SearchPredicting.tsx 应读取 data.fallback 字段"""
        source = _read(SEARCH_PREDICTING_TSX)
        assert "data.fallback" in source, (
            "SearchPredicting.tsx 未读取 data.fallback 字段（与后端字段名不一致）"
        )

    def test_frontend_search_predicting_reads_fallback_message(self):
        """前端 SearchPredicting.tsx 应读取 data.fallback_message 字段"""
        source = _read(SEARCH_PREDICTING_TSX)
        assert "data.fallback_message" in source, (
            "SearchPredicting.tsx 未读取 data.fallback_message 字段（与后端字段名不一致）"
        )

    def test_backend_field_name_matches_frontend(self):
        """后端写入的字段名与前端读取的字段名应完全匹配（契约一致性）"""
        backend_source = _read(PREDICTION_PY)
        # 提取后端写入的字段名
        backend_fields = set(re.findall(r'response_data\["(\w+)"\]', backend_source))
        assert "fallback" in backend_fields
        assert "fallback_message" in backend_fields

        # 前端两个文件都应读取这两个字段名
        for frontend_file, name in [
            (AI_PREDICTION_TSX, "AIPrediction.tsx"),
            (SEARCH_PREDICTING_TSX, "SearchPredicting.tsx"),
        ]:
            frontend_source = _read(frontend_file)
            assert "data.fallback" in frontend_source, (
                f"{name} 未读取 data.fallback（后端字段名 fallback 不匹配）"
            )
            assert "data.fallback_message" in frontend_source, (
                f"{name} 未读取 data.fallback_message（后端字段名 fallback_message 不匹配）"
            )


# --------------------------------------------------------------------------
# 二、兜底文案全链路一致性（后端 -> 文档 -> 前端展示）
# --------------------------------------------------------------------------

class TestFallbackMessageTextConsistency:
    """兜底提示文案应在后端、产品说明书、前端三处保持一致"""

    def test_backend_fallback_message_text(self):
        """后端 fallback_message 文案应为预期值"""
        source = _read(PREDICTION_PY)
        assert EXPECTED_FALLBACK_MESSAGE in source, (
            f"后端 prediction.py 未包含预期兜底文案：{EXPECTED_FALLBACK_MESSAGE}"
        )

    def test_product_manual_fallback_message_text(self):
        """产品说明书应包含相同兜底文案"""
        content = _read(PRODUCT_MANUAL)
        # 文档中文案末尾可能有句号差异，检查核心文案存在
        assert "AI模板未配置，请联系管理员" in content, (
            "产品说明书未包含兜底文案前半段"
        )
        assert "当前使用默认兜底模板进行预测分析" in content, (
            "产品说明书未包含兜底文案后半段"
        )

    def test_frontend_displays_fallback_msg_variable(self):
        """前端应展示 fallbackMsg 变量（该变量值来自后端 fallback_message）"""
        ai_source = _read(AI_PREDICTION_TSX)
        # AIPrediction.tsx 应将 data.fallback_message 赋给 fallbackMsg
        assert re.search(r"setFallbackMsg\(data\.fallback_message\)", ai_source), (
            "AIPrediction.tsx 未将 data.fallback_message 赋给 fallbackMsg"
        )
        # 横幅应渲染 {fallbackMsg}
        assert "{fallbackMsg}" in ai_source, (
            "AIPrediction.tsx 横幅未渲染 {fallbackMsg}"
        )

    def test_frontend_search_result_displays_fallback_message(self):
        """SearchResult 应展示 fallbackMessage（值链：后端 -> SearchPredicting -> PredResult -> SearchResult）"""
        predicting_source = _read(SEARCH_PREDICTING_TSX)
        result_source = _read(SEARCH_RESULT_TSX)

        # SearchPredicting 应将 data.fallback_message 赋给 PredResult.fallbackMessage
        assert re.search(
            r"fallbackMessage\s*:\s*data\.fallback_message", predicting_source
        ), "SearchPredicting.tsx 未将 data.fallback_message 透传为 fallbackMessage"

        # SearchResult 应从 result 解构 fallbackMessage
        destructure = re.search(r"const\s*\{([^}]*)\}\s*=\s*result", result_source, re.DOTALL)
        assert destructure, "SearchResult.tsx 未找到 const {...} = result 解构"
        assert "fallbackMessage" in destructure.group(1), (
            "SearchResult.tsx 未从 result 解构 fallbackMessage"
        )
        # SearchResult 横幅应渲染 {fallbackMessage}
        assert "{fallbackMessage}" in result_source, (
            "SearchResult.tsx 横幅未渲染 {fallbackMessage}"
        )


# --------------------------------------------------------------------------
# 三、PredResult 接口 <-> SearchPredicting 构造 <-> SearchResult 解构 字段名一致性
# --------------------------------------------------------------------------

class TestPredResultFieldChainConsistency:
    """PredResult 接口字段名应在 SearchPredicting 构造与 SearchResult 解构中保持一致"""

    def test_pred_result_interface_has_fallback_fields(self):
        """shared.ts 的 PredResult 接口应声明 fallback 和 fallbackMessage 字段"""
        content = _read(SHARED_TS)
        iface = re.search(r"export interface PredResult \{([^}]*)\}", content, re.DOTALL)
        assert iface, "PredResult 接口未找到"
        body = iface.group(1)
        assert re.search(r"fallback\s*\?\s*:\s*boolean", body), (
            "PredResult 缺少 fallback?: boolean"
        )
        assert re.search(r"fallbackMessage\s*\?\s*:\s*string", body), (
            "PredResult 缺少 fallbackMessage?: string"
        )

    def test_search_predicting_assigns_both_fields(self):
        """SearchPredicting 构造 PredResult 时应同时赋值 fallback 和 fallbackMessage"""
        content = _read(SEARCH_PREDICTING_TSX)
        obj = re.search(r"const result:\s*PredResult\s*=\s*\{([^}]*)\}", content, re.DOTALL)
        assert obj, "未找到 const result: PredResult = {...}"
        body = obj.group(1)
        assert re.search(r"fallback\s*:\s*data\.fallback\b", body), (
            "PredResult 构造未赋值 fallback: data.fallback"
        )
        assert re.search(r"fallbackMessage\s*:\s*data\.fallback_message\b", body), (
            "PredResult 构造未赋值 fallbackMessage: data.fallback_message"
        )

    def test_search_result_destructures_fallback_message(self):
        """SearchResult 应从 result 解构 fallbackMessage 字段"""
        content = _read(SEARCH_RESULT_TSX)
        destructure = re.search(r"const\s*\{([^}]*)\}\s*=\s*result", content, re.DOTALL)
        assert destructure, "SearchResult.tsx 未找到 const {...} = result 解构"
        assert "fallbackMessage" in destructure.group(1), (
            "SearchResult.tsx 未解构 fallbackMessage（与 PredResult.fallbackMessage 字段名不一致）"
        )

    def test_field_chain_no_name_drift(self):
        """字段名在整条透传链路上不应发生漂移

        链路：后端 fallback_message
            -> SearchPredicting 读取 data.fallback_message 赋值 PredResult.fallbackMessage
            -> SearchResult 解构 result.fallbackMessage 渲染 {fallbackMessage}
        """
        predicting = _read(SEARCH_PREDICTING_TSX)
        result = _read(SEARCH_RESULT_TSX)

        # SearchPredicting: data.fallback_message -> fallbackMessage
        assert re.search(
            r"fallbackMessage\s*:\s*data\.fallback_message", predicting
        ), "链路断裂：SearchPredicting 未将 data.fallback_message 映射为 fallbackMessage"

        # SearchResult: 解构 fallbackMessage 并渲染
        destructure = re.search(r"const\s*\{([^}]*)\}\s*=\s*result", result, re.DOTALL)
        assert destructure and "fallbackMessage" in destructure.group(1), (
            "链路断裂：SearchResult 未解构 fallbackMessage"
        )
        assert "{fallbackMessage}" in result, (
            "链路断裂：SearchResult 未渲染 {{fallbackMessage}}"
        )


# --------------------------------------------------------------------------
# 四、兜底横幅样式契约一致性（两个前端页面应使用相同样式）
# --------------------------------------------------------------------------

class TestBannerStyleConsistency:
    """AIPrediction 与 SearchResult 的兜底横幅应使用相同的 amber 样式"""

    @pytest.mark.parametrize("tsx_path,name", [
        (AI_PREDICTION_TSX, "AIPrediction.tsx"),
        (SEARCH_RESULT_TSX, "SearchResult.tsx"),
    ])
    def test_both_pages_have_amber_banner(self, tsx_path, name):
        """两个页面的兜底横幅都应包含相同的 amber 样式类"""
        content = _read(tsx_path)
        for cls in ["bg-amber-50", "border-amber-200", "text-amber-700",
                     "rounded-lg", "px-4", "py-3", "text-sm"]:
            assert cls in content, f"{name} 横幅缺少样式类: {cls}"

    @pytest.mark.parametrize("tsx_path,name", [
        (AI_PREDICTION_TSX, "AIPrediction.tsx"),
        (SEARCH_RESULT_TSX, "SearchResult.tsx"),
    ])
    def test_both_pages_use_alert_triangle(self, tsx_path, name):
        """两个页面的兜底横幅都应使用 AlertTriangle 图标"""
        content = _read(tsx_path)
        assert "<AlertTriangle" in content, f"{name} 未使用 <AlertTriangle> 图标"
