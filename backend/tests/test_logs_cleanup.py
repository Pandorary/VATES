"""TDD 测试：验证 .claude/logs/ 历史日志已清理且被 .gitignore 忽略。

覆盖三个清理目标：
1. git 不再跟踪任何 conversation-*.txt 日志文件
2. 文件系统中 .claude/logs/ 下不存在 conversation-*.txt
3. .gitignore 包含 .claude/logs/ 条目，新增文件被 git 忽略
"""

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
LOGS_DIR = REPO_ROOT / ".claude" / "logs"
GITIGNORE = REPO_ROOT / ".gitignore"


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


def _git_check_ignored(rel_path: str) -> bool:
    """返回 git 是否忽略指定相对路径文件。"""
    result = subprocess.run(
        ["git", "check-ignore", rel_path],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def test_no_conversation_logs_tracked_by_git():
    """git 不应跟踪 .claude/logs/ 下任何 conversation-*.txt 文件。"""
    tracked = _git_ls_files(".claude/logs/")
    offenders = [f for f in tracked if f.startswith(".claude/logs/conversation-")]
    assert not offenders, f"git 仍跟踪 {len(offenders)} 个日志文件: {offenders[:5]}..."


def test_no_conversation_logs_on_filesystem():
    """文件系统中 .claude/logs/ 下不应存在 conversation-*.txt 文件。"""
    if not LOGS_DIR.exists():
        return  # 目录不存在也算通过
    remaining = list(LOGS_DIR.glob("conversation-*.txt"))
    assert not remaining, f"磁盘仍存在 {len(remaining)} 个日志文件: {[p.name for p in remaining[:5]]}"


def test_gitignore_contains_logs_entry():
    """ .gitignore 应包含 .claude/logs/ 条目。"""
    content = GITIGNORE.read_text(encoding="utf-8")
    lines = [ln.strip() for ln in content.splitlines()]
    assert ".claude/logs/" in lines, ".gitignore 缺少 .claude/logs/ 条目"


def test_new_file_in_logs_dir_is_ignored():
    """在 .claude/logs/ 下新建文件应被 git 忽略（不显示在 git status）。"""
    # 用 git check-ignore 验证，不实际污染工作区
    assert _git_check_ignored(".claude/logs/test.txt"), (
        ".claude/logs/test.txt 未被 git 忽略，请检查 .gitignore"
    )
