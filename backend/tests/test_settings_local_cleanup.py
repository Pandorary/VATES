"""TDD 测试：验证 .claude/settings.local.json 已移除 Stop hook 和 save_transcript 权限条目。

背景：save_transcript.py 脚本已删除，settings.local.json 中对应的：
1. hooks 字段（Stop hook 配置）应已移除
2. permissions.allow 中 save_transcript.py 相关条目应已移除
"""

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SETTINGS_FILE = REPO_ROOT / ".claude" / "settings.local.json"


def _load_settings() -> dict:
    """以 UTF-8 编码加载 settings.local.json。"""
    return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))


def test_settings_file_exists():
    """settings.local.json 文件必须存在。"""
    assert SETTINGS_FILE.exists(), f"文件不存在: {SETTINGS_FILE}"


def test_settings_json_valid():
    """settings.local.json 必须是合法 JSON。"""
    data = _load_settings()
    assert isinstance(data, dict), "顶层应为 JSON 对象"


def test_no_hooks_field():
    """hooks 字段应已完全移除。"""
    data = _load_settings()
    assert "hooks" not in data, (
        f"hooks 字段仍存在: {json.dumps(data.get('hooks'), ensure_ascii=False)}"
    )


def test_no_save_transcript_in_permissions_allow():
    """permissions.allow 中不应包含任何 save_transcript 相关条目。"""
    data = _load_settings()
    allow = data.get("permissions", {}).get("allow", [])
    offenders = [entry for entry in allow if "save_transcript" in entry]
    assert not offenders, f"仍有 save_transcript 条目: {offenders}"


def test_permissions_allow_is_list():
    """permissions.allow 应为非空列表（删除后不应意外清空其他条目）。"""
    data = _load_settings()
    allow = data.get("permissions", {}).get("allow")
    assert isinstance(allow, list), "permissions.allow 应为列表"
    assert len(allow) > 0, "permissions.allow 不应为空"
