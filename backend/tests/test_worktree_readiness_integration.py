"""集成测试：验证整个测试套件在 worktree（干净 checkout）环境下的可复现性。

worktree 中 gitignored 文件（如 .claude/settings.local.json）不存在。任何读取
这些文件的测试都会在 worktree/CI 中 FileNotFoundError。本测试跨文件扫描所有
测试模块，确保没有任何 test_*.py 文件读取 gitignored 的 settings.local.json，
从集成层面保障测试套件的 worktree 就绪性。

与 test_log_task_integration_no_gitignored_dep.py 的区别：
- 后者仅针对 test_log_task_integration.py 单个文件做 AST 级精确检查
- 本测试覆盖 backend/tests/ 下所有 test_*.py 文件，作为跨模块的安全网
"""

import ast
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent

# 防护测试文件：合法地在源代码中提及 SETTINGS_FILE 字符串（用于检查模式），
# 但不实际读取该文件。需从扫描中排除。
GUARD_FILES = {
    "test_log_task_integration_no_gitignored_dep.py",
    "test_worktree_readiness_integration.py",
}


def _collect_test_files() -> list[Path]:
    """收集 backend/tests/ 下所有 test_*.py 文件（排除防护文件自身）。"""
    return sorted(
        p for p in TESTS_DIR.glob("test_*.py")
        if p.name not in GUARD_FILES
    )


def _has_settings_file_read_calls(source: str) -> bool:
    """通过 AST 检测源代码是否包含 SETTINGS_FILE.read_text/.exists 等调用。

    精确匹配属性调用，避免误报字符串字面量中的提及。
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False

    for node in ast.walk(tree):
        # 检测 SETTINGS_FILE.read_text(...) / SETTINGS_FILE.exists() 等调用
        if isinstance(node, ast.Call):
            func = node.func
            if (isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name)
                    and func.value.id == "SETTINGS_FILE"
                    and func.attr in ("read_text", "read_bytes", "exists", "open")):
                return True
    return False


def test_no_test_file_reads_gitignored_settings():
    """所有 test_*.py 文件不得读取 gitignored 的 settings.local.json。

    通过 AST 检测 SETTINGS_FILE.read_text/.exists 等实际文件读取调用。
    出现这些调用的测试在 worktree（settings.local.json 不存在）中会失败。
    """
    offenders = []
    for test_file in _collect_test_files():
        source = test_file.read_text(encoding="utf-8")
        if _has_settings_file_read_calls(source):
            offenders.append(test_file.name)
    assert not offenders, (
        "以下测试文件读取 gitignored 的 settings.local.json，"
        f"在 worktree 中会失败: {offenders}"
    )


def test_test_settings_local_cleanup_file_absent():
    """test_settings_local_cleanup.py 应已从测试目录中删除。

    该文件 5 个测试全部读取 gitignored 文件，已删除。本集成测试作为
    跨模块安全网，防止该文件被误恢复。
    """
    cleanup_file = TESTS_DIR / "test_settings_local_cleanup.py"
    assert not cleanup_file.exists(), (
        f"test_settings_local_cleanup.py 不应存在（依赖 gitignored 文件）: {cleanup_file}"
    )


def test_guard_test_file_exists():
    """防护测试文件 test_log_task_integration_no_gitignored_dep.py 必须存在。

    该文件通过 AST 检查确保 test_log_task_integration.py 不依赖 gitignored
    文件。本集成测试验证防护机制本身在位，形成双层守护。
    """
    guard_file = TESTS_DIR / "test_log_task_integration_no_gitignored_dep.py"
    assert guard_file.exists(), (
        "防护测试文件缺失: test_log_task_integration_no_gitignored_dep.py"
    )
