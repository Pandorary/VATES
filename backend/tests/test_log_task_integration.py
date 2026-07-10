"""集成测试：验证删除创建日志定时任务后，各模块状态全局一致。

单测分别验证了 settings.local.json、save_transcript.py、.claude/logs/ 三个组件，
本集成测试验证它们之间的协作一致性：
1. 日志生成链路完全断开（hook 配置 + 脚本 + gitignore 三重保险）
2. git 暂存区状态一致（脚本与全部日志均为已暂存删除，git_push.py 保留）
3. 全项目无 save_transcript 残留引用（排除测试文件自身）
4. settings.local.json 仍被 git 忽略（配置变更为本地生效）
5. permissions.allow 数组删除条目后 JSON 结构完整（逗号/括号匹配）
"""

import json
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SETTINGS_FILE = REPO_ROOT / ".claude" / "settings.local.json"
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


def test_log_generation_pipeline_fully_broken():
    """集成验证：日志生成链路在三个环节均被切断。

    1. settings.local.json 无 hooks 字段 -> hook 不会被触发
    2. save_transcript.py 不存在 -> 即使 hook 触发也无处执行
    3. .gitignore 忽略 .claude/logs/ -> 即使生成也不会进 git
    """
    settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    assert "hooks" not in settings, "hook 配置仍存在，链路第一环未断"

    assert not (SCRIPTS_DIR / "save_transcript.py").exists(), (
        "脚本仍存在，链路第二环未断"
    )

    assert _git_check_ignored(".claude/logs/test.txt"), (
        ".gitignore 未忽略 .claude/logs/，链路第三环未断"
    )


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


def test_permissions_allow_structure_intact_after_removal():
    """集成验证：删除 2 条 save_transcript 权限后，permissions.allow 结构完整。

    验证：列表非空、无尾逗号导致的 JSON 错误、无 save_transcript 残留。
    """
    raw = SETTINGS_FILE.read_text(encoding="utf-8")
    data = json.loads(raw)

    allow = data.get("permissions", {}).get("allow")
    assert isinstance(allow, list), "permissions.allow 不是列表"
    assert len(allow) > 10, (
        f"permissions.allow 条目过少 ({len(allow)})，可能误删了其他条目"
    )

    offenders = [e for e in allow if "save_transcript" in e]
    assert not offenders, f"permissions.allow 仍有 save_transcript 条目: {offenders}"


def test_gitignore_entries_consistent():
    """集成验证：.gitignore 同时包含 logs 忽略和 settings.local.json 忽略。"""
    lines = [ln.strip() for ln in GITIGNORE.read_text(encoding="utf-8").splitlines()]
    assert ".claude/logs/" in lines, ".gitignore 缺少 .claude/logs/"
    assert ".claude/settings.local.json" in lines, (
        ".gitignore 缺少 .claude/settings.local.json"
    )
