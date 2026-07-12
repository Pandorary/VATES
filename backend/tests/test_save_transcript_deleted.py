"""TDD 测试：验证 save_transcript.py 已删除，且 git_push.py 仍被保留与跟踪。"""

import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / ".claude" / "scripts"
SAVE_TRANSCRIPT = SCRIPTS_DIR / "save_transcript.py"
GIT_PUSH = SCRIPTS_DIR / "git_push.py"


def _git_ls_files(path: str) -> list[str]:
    """返回 git 在指定路径下跟踪的文件列表。"""
    result = subprocess.run(
        ["git", "ls-files", path],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def test_save_transcript_file_deleted():
    """save_transcript.py 文件应已从磁盘删除。"""
    assert not SAVE_TRANSCRIPT.exists(), f"文件仍存在: {SAVE_TRANSCRIPT}"


def test_save_transcript_not_tracked_by_git():
    """git 不应再跟踪 save_transcript.py。"""
    tracked = _git_ls_files(".claude/scripts/")
    assert ".claude/scripts/save_transcript.py" not in tracked, (
        f"git 仍跟踪 save_transcript.py: {tracked}"
    )


def test_git_push_file_still_exists():
    """git_push.py 文件必须保留，禁止误删。"""
    assert GIT_PUSH.exists(), f"git_push.py 被误删: {GIT_PUSH}"


def test_git_push_still_tracked():
    """git 仍跟踪 git_push.py。"""
    tracked = _git_ls_files(".claude/scripts/")
    assert ".claude/scripts/git_push.py" in tracked, (
        f"git_push.py 未被跟踪: {tracked}"
    )


def test_scripts_dir_not_empty():
    """删除后 .claude/scripts/ 目录不应为空（至少保留 git_push.py）。"""
    remaining = list(SCRIPTS_DIR.iterdir())
    names = [p.name for p in remaining]
    assert "git_push.py" in names, f"目录内容: {names}"


def test_no_orphaned_deleted_test_module_references():
    """全项目（排除 worktree 副本和 tests 自身）无被删测试模块的残留引用。

    验证 test_settings_local_cleanup 被删除的测试模块名，未在其他源文件、
    配置或脚本中被 import / 引用。
    """
    deleted_modules = [
        "test_settings_local_cleanup",
    ]

    for module in deleted_modules:
        result = subprocess.run(
            ["git", "grep", "-l", module,
             ":!.walle/",
             ":!backend/tests/"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        offenders = [
            ln.strip() for ln in result.stdout.splitlines() if ln.strip()
        ]
        assert not offenders, (
            f"模块名 \"{module}\" 在以下文件中仍有引用: {offenders}"
        )


def test_settings_local_cleanup_file_deleted():
    """test_settings_local_cleanup.py 应已从磁盘删除。

    该文件 5 个测试全部读取 gitignored 的 settings.local.json，在 worktree/CI
    干净 checkout 中必然 FileNotFoundError。验证的是一次性清理任务（commit e6f8c6b
    已完成），无保留价值。
    """
    cleanup_test_file = Path(__file__).resolve().parent / "test_settings_local_cleanup.py"
    assert not cleanup_test_file.exists(), (
        f"文件应已删除（依赖 gitignored 的 settings.local.json）: {cleanup_test_file}"
    )


def test_settings_local_cleanup_not_tracked_by_git():
    """git 不应跟踪 test_settings_local_cleanup.py。"""
    tracked = _git_ls_files("backend/tests/")
    assert "backend/tests/test_settings_local_cleanup.py" not in tracked, (
        f"git 仍跟踪 test_settings_local_cleanup.py: {tracked}"
    )
