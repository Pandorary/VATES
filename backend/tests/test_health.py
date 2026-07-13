"""单元测试：health_check 函数 + APP_VERSION 配置值 semver 校验

TestHealthCheck: 直接 await health_check() 调用，验证返回值结构（不经过 HTTP）。
TestAppVersionConfig: 验证 settings.APP_VERSION 是非空字符串且匹配 semver 格式。

测试断言「当前配置值匹配 semver」，不硬编码具体版本号，
确保 .env 覆盖版本号时测试仍然有效。
"""
import re

import pytest

from config import settings
from app.main import health_check

# semver 正则：MAJOR.MINOR.PATCH + 可选 pre-release + 可选 build metadata
# 与 test_health_integration.py 保持一致
# 参考 https://semver.org/#is-there-a-suggested-regular-expression-regex-to-check-a-semver-string
SEMVER_PATTERN = re.compile(
    r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z-]+)?(?:\+[0-9A-Za-z-]+)?$"
)


class TestHealthCheck:
    """health_check 函数单元测试（直接调用，不经过 HTTP）"""

    @pytest.mark.asyncio
    async def test_returns_dict_with_three_fields(self):
        """返回值应包含且仅包含 status / app / version 三个字段"""
        result = await health_check()
        assert isinstance(result, dict)
        assert set(result.keys()) == {"status", "app", "version"}, (
            f"键集合应为 {{status, app, version}}，实际为 {set(result.keys())}"
        )

    @pytest.mark.asyncio
    async def test_status_is_ok(self):
        """status 字段值应为 'ok'"""
        result = await health_check()
        assert result["status"] == "ok"

    @pytest.mark.asyncio
    async def test_app_matches_settings(self):
        """app 字段值应与 settings.APP_NAME 一致"""
        result = await health_check()
        assert result["app"] == settings.APP_NAME

    @pytest.mark.asyncio
    async def test_version_matches_settings(self):
        """version 字段值应与 settings.APP_VERSION 一致"""
        result = await health_check()
        assert result["version"] == settings.APP_VERSION

    @pytest.mark.asyncio
    async def test_version_is_valid_semver(self):
        """version 字段应匹配 semver 正则"""
        result = await health_check()
        assert SEMVER_PATTERN.match(result["version"]) is not None, (
            f"version '{result['version']}' 不是合法 semver"
        )


class TestAppVersionConfig:
    """APP_VERSION 配置值校验"""

    def test_app_version_is_non_empty_string(self):
        """APP_VERSION 应为非空字符串"""
        assert isinstance(settings.APP_VERSION, str), (
            f"APP_VERSION 应为 str 类型，实际为 {type(settings.APP_VERSION).__name__}"
        )
        assert len(settings.APP_VERSION) > 0, "APP_VERSION 不应为空字符串"

    def test_app_version_matches_semver_pattern(self):
        """APP_VERSION 应匹配 semver 格式（MAJOR.MINOR.PATCH）"""
        version = settings.APP_VERSION
        assert SEMVER_PATTERN.match(version) is not None, (
            f"APP_VERSION '{version}' 不是合法 semver，"
            f"期望格式: MAJOR.MINOR.PATCH（如 1.0.0），"
            f"可选 pre-release（如 1.0.0-alpha）和 build metadata（如 1.0.0+build.1）"
        )
