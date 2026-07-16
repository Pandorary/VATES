"""集成测试：reverse_string 模块集成与不变量验证。

本测试验证 string_utils 模块在 app.services 包中的集成正确性，
以及 reverse_string 函数的数学不变量（单测仅覆盖具体输入输出，
此处验证跨属性的一致性约束）。

验证清单对应项：
- 功能验证 1：模块可通过 app.services 包路径正确导入
- 边界验证：自反性、长度保持、字符集合保持等不变量
- 回归验证：导入 string_utils 不破坏 app.services 包的其他子模块导入
"""
import string

from app.services.string_utils import reverse_string


# --------------------------------------------------------------------------
# 一、模块集成：app.services 包导入链路
# --------------------------------------------------------------------------

def test_module_importable_from_app_services():
    """string_utils 应能通过 app.services 包路径正确导入（与 llm.py 等同级模块一致）。"""
    import app.services.string_utils as mod
    assert hasattr(mod, "reverse_string")
    assert callable(mod.reverse_string)


def test_import_does_not_break_sibling_modules():
    """导入 string_utils 不应破坏 app.services 包中其他同级模块的导入。"""
    # 触发 string_utils 的导入
    from app.services.string_utils import reverse_string  # noqa: F401
    # 验证同级模块 llm 仍可正常导入（回归保护）
    import app.services.llm  # noqa: F401


# --------------------------------------------------------------------------
# 二、不变量验证：reverse_string 的数学性质
# --------------------------------------------------------------------------

def test_involution_property():
    """自反性：reverse(reverse(s)) == s（对任意字符串成立）。

    单测仅验证回文（abcba->abcba）这一特例，此处验证任意输入的双重反转不变量。
    """
    samples = ["", "a", "hello", "你好世界", "abc你好", "a,b,c", "hello world"]
    for s in samples:
        assert reverse_string(reverse_string(s)) == s, f"自反性失败: {s!r}"


def test_length_preserved():
    """长度不变量：len(reverse(s)) == len(s)（对任意字符串成立）。"""
    samples = ["", "a", "hello", "你好世界", "abc你好", "a,b,c", "hello world"]
    for s in samples:
        assert len(reverse_string(s)) == len(s), f"长度不一致: {s!r}"


def test_charset_preserved():
    """字符集合不变量：reverse(s) 的字符多重集与 s 相同。"""
    samples = ["hello", "你好世界", "abc你好", "a,b,c"]
    for s in samples:
        assert sorted(reverse_string(s)) == sorted(s), f"字符集合不一致: {s!r}"


def test_single_char_is_identity():
    """单字符不变量：任意单字符反转后为自身（对全部 ASCII 可见字符成立）。"""
    for ch in string.printable:
        assert reverse_string(ch) == ch, f"单字符反转失败: {ch!r}"
