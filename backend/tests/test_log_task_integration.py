"""集成测试：验证删除创建日志定时任务后，各模块状态全局一致。

仅验证版本控制可复现的状态（git 暂存区、残留引用、gitignore 规则），
不依赖 gitignored 的 settings.local.json（该文件在 worktree/CI 中不存在）：
1. git 暂存区状态一致（脚本与全部日志均为已暂存删除，git_push.py 保留）
2. 全项目无 save_transcript 残留引用（排除测试文件自身）
3. settings.local.json 仍被 git 忽略（配置变更为本地生效）
4. .gitignore 同时包含 logs 和 settings.local.json 忽略条目
"""

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / ".claude" / "scripts"
LOGS_DIR = REPO_ROOT / ".claude" / "logs"
GITIGNORE = REPO_ROOT / ".gitignore"


def _git(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )


def _git_ls_files(path: str) -> list[str]:
    result = _git(["ls-files", path])
    return [ln.strip() for ln in result.stdout.splitlines() if ln.strip()]


def _git_check_ignored(rel_path: str) -> bool:
    result = subprocess.run(
        ["git", "check-ignore", rel_path],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def test_git_staging_consistent():
    """集成验证：git 暂存区一致——脚本与日志均已暂存删除，git_push.py 保留跟踪。"""
    tracked_scripts = _git_ls_files(".claude/scripts/")
    assert ".claude/scripts/save_transcript.py" not in tracked_scripts
    assert ".claude/scripts/git_push.py" in tracked_scripts

    tracked_logs = _git_ls_files(".claude/logs/")
    conversation_logs = [f for f in tracked_logs if "conversation-" in f]
    assert not conversation_logs, (
        f"git 仍跟踪 {len(conversation_logs)} 个日志文件"
    )


def test_no_orphaned_save_transcript_references():
    """集成验证：全项目（排除测试文件）无 save_transcript 残留引用。"""
    result = subprocess.run(
        ["git", "grep", "-l", "save_transcript"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    offenders = []
    for ln in result.stdout.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        # 排除测试文件自身（它们合法地提及被删除的目标）
        if ln.startswith("backend/tests/test_"):
            continue
        offenders.append(ln)
    assert not offenders, f"项目中有 save_transcript 残留引用: {offenders}"


def test_settings_local_json_still_ignored():
    """集成验证：settings.local.json 仍被 .gitignore 忽略，配置变更为本地生效。"""
    assert _git_check_ignored(".claude/settings.local.json"), (
        "settings.local.json 未被忽略，配置变更会污染 git"
    )


def test_gitignore_entries_consistent():
    """集成验证：.gitignore 同时包含 logs 忽略和 settings.local.json 忽略。"""
    lines = [ln.strip() for ln in GITIGNORE.read_text(encoding="utf-8").splitlines()]
    assert ".claude/logs/" in lines, ".gitignore 缺少 .claude/logs/"
    assert ".claude/settings.local.json" in lines, (
        ".gitignore 缺少 .claude/settings.local.json"
    )
