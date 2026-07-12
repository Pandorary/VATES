"""防护测试：确保 test_no_orphaned_deleted_test_module_references 的 deleted_modules
仅列出实际被删除的测试模块。

背景：test_log_task_integration 仅被修改（移除依赖 gitignored 文件的测试），未被整文件删除。
若将其误列入 deleted_modules，docstring 与实际行为不符，且语义上暗示该模块已不存在。
"""

import ast
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parent / "test_save_transcript_deleted.py"


def _extract_deleted_modules(source: str) -> list[str]:
    """从 test_no_orphaned_deleted_test_module_references 中提取 deleted_modules 列表值。

    通过 AST 解析定位函数内的赋值语句 deleted_modules = [...]，返回列表中的字符串字面量。
    """
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        if node.name != "test_no_orphaned_deleted_test_module_references":
            continue
        for child in ast.walk(node):
            if (isinstance(child, ast.Assign)
                    and len(child.targets) == 1
                    and isinstance(child.targets[0], ast.Name)
                    and child.targets[0].id == "deleted_modules"
                    and isinstance(child.value, ast.List)):
                return [
                    elt.value
                    for elt in child.value.elts
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                ]
    return []


def test_deleted_modules_only_contains_actually_deleted():
    """deleted_modules 仅应包含 test_settings_local_cleanup（整文件删除的模块）。

    test_log_task_integration 仅被修改（移除部分测试），文件仍存在，不应列入已删除模块。
    """
    source = MODULE_PATH.read_text(encoding="utf-8")
    deleted_modules = _extract_deleted_modules(source)

    assert "test_settings_local_cleanup" in deleted_modules, (
        "deleted_modules 应包含 test_settings_local_cleanup"
    )
    assert "test_log_task_integration" not in deleted_modules, (
        "test_log_task_integration 仅被修改未被删除，不应出现在 deleted_modules 中: "
        f"{deleted_modules}"
    )


def test_deleted_modules_not_empty():
    """deleted_modules 不应为空列表（至少应检查 test_settings_local_cleanup）。"""
    source = MODULE_PATH.read_text(encoding="utf-8")
    deleted_modules = _extract_deleted_modules(source)
    assert len(deleted_modules) > 0, "deleted_modules 不应为空"
