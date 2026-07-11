"""
pyproject.toml pytest 配置单元测试（TDD — RED phase）

验证 pytest 官方推荐的 pythonpath 配置方式：
  [tool.pytest.ini_options]
  pythonpath = [".", "backend"]

替代 conftest.py 中的 sys.path hack。
"""
import os
import sys
import tomllib
from pathlib import Path


def _find_pyproject_toml() -> Path:
    """从测试文件位置向上查找项目根目录的 pyproject.toml"""
    tests_dir = Path(__file__).resolve().parent  # backend/tests/
    backend_dir = tests_dir.parent               # backend/
    project_root = backend_dir.parent            # 项目根目录
    return project_root / "pyproject.toml"


class TestPyprojectTomlExists:
    """pyproject.toml 文件存在性"""

    def test_pyproject_toml_exists(self):
        """项目根目录必须存在 pyproject.toml"""
        path = _find_pyproject_toml()
        assert path.exists(), f"缺少 {path}"
        assert path.is_file(), f"{path} 不是文件"

    def test_pyproject_toml_is_valid_toml(self):
        """pyproject.toml 必须是合法的 TOML 文件"""
        path = _find_pyproject_toml()
        with open(path, "rb") as f:
            data = tomllib.load(f)
        assert isinstance(data, dict), "TOML 顶层应为 dict"


class TestPytestIniOptionsSection:
    """[tool.pytest.ini_options] 段配置"""

    def test_has_pytest_ini_options(self):
        """必须包含 [tool.pytest.ini_options] 配置段"""
        path = _find_pyproject_toml()
        with open(path, "rb") as f:
            data = tomllib.load(f)
        assert "tool" in data, "缺少 [tool] 段"
        assert "pytest" in data["tool"], "缺少 [tool.pytest] 段"
        assert "ini_options" in data["tool"]["pytest"], (
            "缺少 [tool.pytest.ini_options] 段"
        )

    def test_pythonpath_is_list(self):
        """pythonpath 必须是列表类型"""
        path = _find_pyproject_toml()
        with open(path, "rb") as f:
            data = tomllib.load(f)
        pythonpath = data["tool"]["pytest"]["ini_options"]["pythonpath"]
        assert isinstance(pythonpath, list), (
            f"pythonpath 应为 list，实际为 {type(pythonpath).__name__}"
        )

    def test_pythonpath_contains_dot(self):
        """pythonpath 必须包含 "."（项目根目录）"""
        path = _find_pyproject_toml()
        with open(path, "rb") as f:
            data = tomllib.load(f)
        pythonpath = data["tool"]["pytest"]["ini_options"]["pythonpath"]
        assert "." in pythonpath, f'pythonpath 缺少 ".": {pythonpath}'

    def test_pythonpath_contains_backend(self):
        """pythonpath 必须包含 "backend" 目录"""
        path = _find_pyproject_toml()
        with open(path, "rb") as f:
            data = tomllib.load(f)
        pythonpath = data["tool"]["pytest"]["ini_options"]["pythonpath"]
        assert "backend" in pythonpath, f'pythonpath 缺少 "backend": {pythonpath}'

    def test_pythonpath_exact_order_and_values(self):
        """pythonpath 精确值应为 [".", "backend"]"""
        path = _find_pyproject_toml()
        with open(path, "rb") as f:
            data = tomllib.load(f)
        pythonpath = data["tool"]["pytest"]["ini_options"]["pythonpath"]
        assert pythonpath == [".", "backend"], (
            f"pythonpath 应为 ['.', 'backend']，实际为 {pythonpath}"
        )


class TestPythonpathEffect:
    """验证 pythonpath 配置的实际导入效果

    这些测试验证 pyproject.toml 的 pythonpath 配置能让 pytest
    发现并导入 config 和 app 模块，无需手动 sys.path hack。
    """

    def test_config_module_importable(self):
        """config 模块应可直接 import（依赖 pythonpath 中的 "."）"""
        import config
        assert config is not None

    def test_app_module_importable(self):
        """backend.app 模块应可直接 import（依赖 pythonpath 中的 "backend"）"""
        from app.main import app
        assert app is not None

    def test_no_sys_path_hack_needed(self):
        """验证测试代码中不需要 sys.path 操作即可导入项目模块"""
        backend_in_path = any(
            p for p in sys.path if p.endswith("backend") and "site-packages" not in p
        )
        # pythonpath 配置项会让 pytest 自动添加路径，
        # 此处只验证模块确实可导入（如果不可导入则上面的测试已失败）
        from config import settings
        assert settings is not None
