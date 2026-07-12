"""防护测试：确保 test_log_task_integration.py 中的测试不依赖 gitignored 文件。

背景：settings.local.json 是 gitignored 文件，在 worktree/CI 干净 checkout 中不存在。
任何调用 SETTINGS_FILE.read_text() 或 SETTINGS_FILE.exists() 的测试都会在 worktree 中
失败（FileNotFoundError）。本测试通过 AST 检查确保模块中无此类依赖。
"""

import ast
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parent / "test_log_task_integration.py"


def _collect_test_function_sources(module_path: Path) -> list[tuple[str, str]]:
    """解析模块，返回所有 test_ 函数的 (函数名, 源代码) 列表。"""
    source = module_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    test_funcs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            func_source = ast.get_source_segment(source, node)
            test_funcs.append((node.name, func_source))
    return test_funcs


def test_no_test_reads_gitignored_settings_file():
    """所有 test_ 函数不得调用 SETTINGS_FILE.read_text() 或 SETTINGS_FILE.exists()。

    这些调用依赖 gitignored 的 settings.local.json，在 worktree 中会 FileNotFoundError。
    """
    test_funcs = _collect_test_function_sources(MODULE_PATH)
    assert len(test_funcs) > 0, "未找到任何 test_ 函数，模块可能损坏"

    forbidden_patterns = ["SETTINGS_FILE.read_text", "SETTINGS_FILE.exists"]
    offenders = []
    for name, source in test_funcs:
        for pattern in forbidden_patterns:
            if pattern in source:
                offenders.append(f"{name}: 包含 {pattern}")
    assert not offenders, (
        f"以下测试依赖 gitignored 的 settings.local.json，在 worktree 中会失败: {offenders}"
    )


def test_expected_test_functions_present():
    """确保保留的 4 个测试函数仍然存在。"""
    test_funcs = _collect_test_function_sources(MODULE_PATH)
    names = {name for name, _ in test_funcs}
    expected = {
        "test_git_staging_consistent",
        "test_no_orphaned_save_transcript_references",
        "test_settings_local_json_still_ignored",
        "test_gitignore_entries_consistent",
    }
    missing = expected - names
    assert not missing, f"缺少预期的测试函数: {missing}"


def test_removed_test_functions_absent():
    """确保已删除的 2 个依赖 gitignored 文件的测试函数不再存在。"""
    test_funcs = _collect_test_function_sources(MODULE_PATH)
    names = {name for name, _ in test_funcs}
    removed = {
        "test_log_generation_pipeline_fully_broken",
        "test_permissions_allow_structure_intact_after_removal",
    }
    present = names & removed
    assert not present, (
        f"以下依赖 gitignored 文件的测试应已删除: {present}"
    )
