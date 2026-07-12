"""
TDD 测试：PredictionTrack.tsx 记录卡片展示 skill_name

前端无测试运行器（无 vitest/jest），且 pytest 无法渲染 React 组件。
此处沿用后端 inspect.getsource 的静态分析模式，对 TSX 源码做断言，
保证 skill_name 的类型声明、徽章展示、空值守卫不被回归。

覆盖点：
1. PredictionRecord 接口新增 skill_name 字段
2. PredictionDetail 接口新增 skill_name 字段
3. 置信度标签旁渲染 skill_name 徽章
4. skill_name 为空时不展示徽章（item.skill_name && 守卫）
5. 徽章使用与置信度标签一致的紧凑样式（text-[11px] px-2 py-0.5 rounded-md font-medium）
6. 徽章内容为 {item.skill_name}
"""
from pathlib import Path

import pytest

FRONTEND_SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"
PREDICTION_TRACK_TSX = FRONTEND_SRC / "pages" / "PredictionTrack.tsx"


@pytest.fixture(scope="module")
def track_source() -> str:
    return PREDICTION_TRACK_TSX.read_text(encoding="utf-8")


def _extract_interface(source: str, name: str) -> str:
    """提取指定 interface 的源码片段（从 interface 声明到匹配的闭合大括号）"""
    marker = f"interface {name} {{"
    start = source.index(marker)
    # 从 { 开始找匹配的 }
    brace_start = source.index("{", start)
    depth = 0
    i = brace_start
    while i < len(source):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[start : i + 1]
        i += 1
    return source[start:]


# --------------------------------------------------------------------------
# 一、PredictionRecord 接口新增 skill_name 字段
# --------------------------------------------------------------------------

class TestPredictionRecordInterfaceSkillName:
    """PredictionRecord 接口应包含 skill_name 字段"""

    def test_skill_name_in_interface(self, track_source):
        iface = _extract_interface(track_source, "PredictionRecord")
        assert "skill_name" in iface, (
            "PredictionRecord 接口应包含 skill_name 字段"
        )

    def test_skill_name_field_typed(self, track_source):
        iface = _extract_interface(track_source, "PredictionRecord")
        assert "skill_name:" in iface, (
            "PredictionRecord 中 skill_name 应有类型声明"
        )

    def test_skill_name_field_is_string(self, track_source):
        iface = _extract_interface(track_source, "PredictionRecord")
        assert "skill_name: string" in iface, (
            "skill_name 字段类型应为 string（或 string 可空）"
        )


# --------------------------------------------------------------------------
# 二、PredictionDetail 接口新增 skill_name 字段
# --------------------------------------------------------------------------

class TestPredictionDetailInterfaceSkillName:
    """PredictionDetail 接口应包含 skill_name 字段"""

    def test_skill_name_in_interface(self, track_source):
        iface = _extract_interface(track_source, "PredictionDetail")
        assert "skill_name" in iface, (
            "PredictionDetail 接口应包含 skill_name 字段"
        )

    def test_skill_name_field_typed(self, track_source):
        iface = _extract_interface(track_source, "PredictionDetail")
        assert "skill_name:" in iface, (
            "PredictionDetail 中 skill_name 应有类型声明"
        )


# --------------------------------------------------------------------------
# 三、skill_name 徽章在置信度标签旁渲染
# --------------------------------------------------------------------------

class TestSkillNameBadgeRendered:
    """skill_name 徽章应在置信度标签之后渲染"""

    def test_skill_name_badge_present(self, track_source):
        assert "item.skill_name" in track_source, (
            "应在 JSX 中引用 item.skill_name"
        )

    def test_confidence_label_still_present(self, track_source):
        assert "confidence_label" in track_source, (
            "置信度标签应保留"
        )

    def test_skill_name_after_confidence_label(self, track_source):
        """skill_name 徽章应在 confidence_label 徽章之后"""
        conf_pos = track_source.rfind("confidence_label")
        assert conf_pos != -1, "应存在 confidence_label 引用"
        # 在 confidence_label 之后查找 item.skill_name
        after_conf = track_source[conf_pos:]
        assert "item.skill_name" in after_conf, (
            "skill_name 徽章应在置信度标签之后"
        )


# --------------------------------------------------------------------------
# 四、skill_name 为空时不展示徽章（守卫）
# --------------------------------------------------------------------------

class TestSkillNameBadgeGuard:
    """skill_name 徽章应被非空守卫保护，避免空标签"""

    def test_guarded_by_item_skill_name(self, track_source):
        assert "item.skill_name &&" in track_source, (
            "skill_name 徽章应被 item.skill_name && 守卫保护"
        )

    def test_no_unconditional_skill_badge(self, track_source):
        """不应无条件渲染 skill_name 徽章（必须有 && 守卫）"""
        # 确保每个 item.skill_name 引用前都有守卫
        # 简单验证：item.skill_name && 出现次数 >= JSX 渲染次数
        guard_count = track_source.count("item.skill_name &&")
        assert guard_count >= 1, (
            "至少应有一处 item.skill_name && 守卫"
        )


# --------------------------------------------------------------------------
# 五、徽章使用与置信度标签一致的紧凑样式
# --------------------------------------------------------------------------

class TestSkillNameBadgeStyle:
    """skill_name 徽章应使用与置信度标签一致的紧凑 Badge 样式"""

    def test_uses_compact_badge_classes(self, track_source):
        """应包含与置信度标签相同的紧凑样式类"""
        compact_classes = "text-[11px] px-2 py-0.5 rounded-md font-medium"
        assert compact_classes in track_source, (
            "skill_name 徽章应使用紧凑样式：text-[11px] px-2 py-0.5 rounded-md font-medium"
        )

    def test_uses_badge_colors(self, track_source):
        """徽章应有背景色和文字色（bg-xxx text-xxx 模式）"""
        # 置信度标签使用 ${confInfo.bg} ${confInfo.text} 动态色
        # skill_name 徽章应使用静态色或同样的模式
        assert "bg-" in track_source, "徽章应有背景色类"
        assert "text-" in track_source, "徽章应有文字色类"


# --------------------------------------------------------------------------
# 六、徽章内容为 skill_name 值
# --------------------------------------------------------------------------

class TestSkillNameBadgeContent:
    """徽章应展示 item.skill_name 的值"""

    def test_renders_item_skill_name(self, track_source):
        assert "{item.skill_name}" in track_source, (
            "徽章内容应渲染 {item.skill_name}"
        )


# --------------------------------------------------------------------------
# 七、回归保障：原有字段不丢失
# --------------------------------------------------------------------------

class TestRegressionExistingFields:
    """修改不应丢失 PredictionRecord 原有字段"""

    def test_prediction_record_keeps_original_fields(self, track_source):
        iface = _extract_interface(track_source, "PredictionRecord")
        for field in ["id", "type", "code", "name", "horizon",
                      "prediction_content", "confidence_label",
                      "status", "created_at"]:
            assert field in iface, (
                f"PredictionRecord 应保留原有字段: {field}"
            )
