"""
TDD 测试：AIPrediction.tsx 展示 skill_name 并随保存传递

前端无测试运行器（无 vitest/jest），且 pytest 无法渲染 React 组件。
此处沿用后端 inspect.getsource 的静态分析模式，对 TSX/api.ts 源码做断言，
保证 skill_name 的读取、展示、清空、保存传递不被回归。

覆盖点：
1. skillName state 声明 + setSkillName
2. selectStockHorizon 中 setSkillName(data.skill_name || "")
3. 重置时清空 setSkillName("")
4. 置信度徽章行追加 skill 标签：Sparkles 图标 + 文本「分析技能：{skillName}」
5. fallbackMsg 非空时 amber 色，正常时 primary 蓝色系
6. skillName 为空时不展示（skillName && 守卫）
7. handleSave 的 savePrediction 参数含 skill_name: skillName
8. api.ts 中 savePrediction TS 类型新增 skill_name 字段
"""
from pathlib import Path

import pytest

FRONTEND_SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"
AIPREDICTION_TSX = FRONTEND_SRC / "pages" / "AIPrediction.tsx"
API_TS = FRONTEND_SRC / "services" / "api.ts"


@pytest.fixture(scope="module")
def aiprediction_source() -> str:
    return AIPREDICTION_TSX.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def api_source() -> str:
    return API_TS.read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# 一、skillName state 声明
# --------------------------------------------------------------------------

class TestSkillNameState:
    def test_state_declared(self, aiprediction_source):
        assert "skillName" in aiprediction_source, "应声明 skillName state"

    def test_setter_declared(self, aiprediction_source):
        assert "setSkillName" in aiprediction_source, "应声明 setSkillName"


# --------------------------------------------------------------------------
# 二、selectStockHorizon 读取 skill_name
# --------------------------------------------------------------------------

class TestSelectStockHorizonReadsSkillName:
    def test_reads_data_skill_name(self, aiprediction_source):
        assert "data.skill_name" in aiprediction_source, (
            "selectStockHorizon 应读取 data.skill_name"
        )

    def test_sets_skill_name_with_fallback(self, aiprediction_source):
        assert 'setSkillName(data.skill_name || "")' in aiprediction_source, (
            "应 setSkillName(data.skill_name || \"\")"
        )

    def test_resets_skill_name_to_empty(self, aiprediction_source):
        assert 'setSkillName("")' in aiprediction_source, (
            "重置时应 setSkillName(\"\")"
        )


# --------------------------------------------------------------------------
# 三、skill 徽章展示
# --------------------------------------------------------------------------

class TestSkillBadgeDisplay:
    def test_skill_label_text(self, aiprediction_source):
        assert "分析技能：" in aiprediction_source, (
            "skill 徽章文本应包含「分析技能：」"
        )

    def test_skill_label_uses_skillName_var(self, aiprediction_source):
        assert "{skillName}" in aiprediction_source, (
            "skill 徽章文本应插入 {skillName}"
        )

    def test_skill_badge_guarded_by_skillName(self, aiprediction_source):
        assert "skillName && (" in aiprediction_source, (
            "skillName 为空时应不展示：需 skillName && (...) 守卫"
        )

    def test_skill_badge_color_ternary(self, aiprediction_source):
        """fallbackMsg 非空 amber，正常 primary 蓝色系"""
        assert 'fallbackMsg ? "bg-amber-50 text-amber-600" : "bg-primary/5 text-primary"' in aiprediction_source, (
            "skill 徽章颜色应随 fallbackMsg 在 amber/primary 间切换"
        )


# --------------------------------------------------------------------------
# 四、handleSave 传递 skill_name
# --------------------------------------------------------------------------

class TestHandleSavePassesSkillName:
    def test_save_param_includes_skill_name(self, aiprediction_source):
        assert "skill_name: skillName" in aiprediction_source, (
            "handleSave 的 savePrediction 参数应含 skill_name: skillName"
        )


# --------------------------------------------------------------------------
# 五、api.ts 类型同步
# --------------------------------------------------------------------------

class TestApiSavePredictionType:
    def _save_prediction_block(self, api_source: str) -> str:
        start = api_source.index("export function savePrediction")
        end = api_source.index("return api.post(`/prediction/save`")
        return api_source[start:end]

    def test_skill_name_field_in_type(self, api_source):
        block = self._save_prediction_block(api_source)
        assert "skill_name" in block, (
            "savePrediction 的 TS 类型应新增 skill_name 字段"
        )

    def test_skill_name_field_is_optional(self, api_source):
        """SearchResult.tsx 不传 skill_name，字段必须可选"""
        block = self._save_prediction_block(api_source)
        assert "skill_name?:" in block, (
            "skill_name 字段应为可选（skill_name?:）以兼容 SearchResult.tsx 调用"
        )
