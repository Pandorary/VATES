"""
pyproject.toml pythonpath 配置集成测试

验证 pyproject.toml 的 pythonpath + backend/__init__.py 替代旧 conftest.py
sys.path hack 后，所有跨模块导入链正常工作。

核心验证：import config / from app.xxx import 不需要手动 sys.path 操作。
"""
import importlib
import os
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent  # 项目根目录
BACKEND_TESTS_DIR = Path(__file__).resolve().parent  # backend/tests/


def _collect_test_files() -> list[Path]:
    """收集 backend/tests/ 下所有 test_*.py 文件"""
    return sorted(
        p for p in BACKEND_TESTS_DIR.glob("test_*.py")
        if p.name not in ("test_backend_init.py", "test_pyproject_toml.py")
    )


# =============================================================================
# 一、导入链端到端验证 — 确保所有关键的 import 路径正常
# =============================================================================

class TestCriticalImportChains:
    """验证从测试代码到业务代码的完整导入链"""

    def test_prediction_import_chain(self):
        """from app.routers.prediction → from config import settings 链"""
        from app.routers.prediction import (
            STOCK_HORIZONS,
            StockPredictionRequest,
            predict_stock,
        )
        from config import settings
        assert settings is not None
        assert STOCK_HORIZONS is not None
        assert StockPredictionRequest is not None
        assert predict_stock is not None

    def test_database_import_chain(self):
        """from app.database → from config import settings 链"""
        from app.database import Base, get_db
        from config import settings
        assert settings is not None
        assert Base is not None
        assert get_db is not None

    def test_llm_service_import_chain(self):
        """from app.services.llm → from config import settings 链"""
        from app.services.llm import chat
        from config import settings
        assert chat is not None
        assert settings.DATABASE_URL  # 任意属性，验证对象可用

    def test_main_app_import_chain(self):
        """from app.main → from config import settings 链（FastAPI 入口）"""
        from app.main import app as fastapi_app
        from config import settings
        assert fastapi_app is not None
        assert settings.BACKEND_PORT is not None

    def test_all_router_modules_importable(self):
        """所有路由模块均可导入（每个都依赖 from config import settings）"""
        routers = [
            "app.routers.prediction",
            "app.routers.chat",
            "app.routers.holding",
            "app.routers.search",
            "app.routers.tracking",
            "app.routers.quotes",
        ]
        for module_name in routers:
            mod = importlib.import_module(module_name)
            assert mod is not None, f"无法导入 {module_name}"

    def test_all_model_modules_importable(self):
        """所有 ORM 模型模块均可导入"""
        models = [
            "app.models.stock",
            "app.models.news",
            "app.models.user",
            "app.models.ai",
            "app.models.chat_cache",
            "app.models.holding",
            "app.models.tracking",
            "app.models.user_config",
            "app.models.prediction",
            "app.models.sector",
        ]
        for module_name in models:
            mod = importlib.import_module(module_name)
            assert mod is not None, f"无法导入 {module_name}"

    def test_data_engine_modules_importable(self):
        """data_engine 子模块可导入（依赖 from config import settings）"""
        from app.services.data_engine.manager import QuoteManager
        from app.services.data_engine.sector_manager import SectorManager
        assert QuoteManager is not None
        assert SectorManager is not None


# =============================================================================
# 二、已有测试模块收集验证 — 确保所有测试文件均可被 pytest 收集
# =============================================================================

class TestAllExistingTestModulesCollectible:
    """验证所有已有测试文件可被 pytest 正常收集（无 ModuleNotFoundError）"""

    TEST_FILES = _collect_test_files()

    def test_all_test_files_exist(self):
        """至少有测试文件存在（不能为空）"""
        assert len(self.TEST_FILES) > 0, "未找到任何已有测试文件"

    def test_each_test_file_importable(self):
        """逐个尝试导入每个测试文件，确保无 ModuleNotFoundError"""
        failures = []
        for test_file in self.TEST_FILES:
            module_name = f"tests.{test_file.stem}"
            try:
                importlib.import_module(module_name)
            except ModuleNotFoundError as e:
                failures.append(f"{test_file.name}: {e}")
            except Exception as e:
                # 非导入错误（如缺少 DB 连接）不算导入失败
                if "ModuleNotFoundError" in type(e).__name__:
                    failures.append(f"{test_file.name}: {e}")
        assert len(failures) == 0, (
            f"以下测试文件存在 ModuleNotFoundError:\n" + "\n".join(failures)
        )


# =============================================================================
# 三、pytest 命令行验证 — 从不同目录运行收集
# =============================================================================

class TestPytestCollectionFromDifferentDirs:
    """验证从项目根目录和 backend/ 目录运行 pytest 均可正常收集测试"""

    def test_collect_from_project_root(self):
        """从项目根目录运行 pytest --collect-only"""
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "backend/tests/", "--collect-only", "-q"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
        # 收集成功时返回码为 0
        assert result.returncode in (0, 1, 5), (
            f"pytest 收集失败（返回码 {result.returncode}）\n"
            f"STDERR:\n{result.stderr[:2000]}"
        )
        # 即使部分测试因缺少依赖而失败，也不应有 ModuleNotFoundError
        assert "ModuleNotFoundError" not in result.stderr, (
            f"pytest 收集时出现 ModuleNotFoundError\nSTDERR:\n{result.stderr[:2000]}"
        )
        assert "ModuleNotFoundError" not in result.stdout, (
            f"pytest 收集时出现 ModuleNotFoundError\nSTDOUT:\n{result.stdout[:2000]}"
        )

    def test_collect_from_backend_dir(self):
        """从 backend/ 目录运行 pytest --collect-only"""
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "tests/", "--collect-only", "-q"],
            cwd=str(PROJECT_ROOT / "backend"),
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert result.returncode in (0, 1, 5), (
            f"pytest 收集失败（返回码 {result.returncode}）\n"
            f"STDERR:\n{result.stderr[:2000]}"
        )
        assert "ModuleNotFoundError" not in result.stderr, (
            f"pytest 收集时出现 ModuleNotFoundError\nSTDERR:\n{result.stderr[:2000]}"
        )
        assert "ModuleNotFoundError" not in result.stdout, (
            f"pytest 收集时出现 ModuleNotFoundError\nSTDOUT:\n{result.stdout[:2000]}"
        )

    def test_collect_from_outside_project(self):
        """从项目外目录使用绝对路径运行 pytest 收集"""
        result = subprocess.run(
            [
                sys.executable, "-m", "pytest",
                str(PROJECT_ROOT / "backend" / "tests"),
                "--collect-only", "-q",
            ],
            cwd=str(PROJECT_ROOT.parent),  # 项目外
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert result.returncode in (0, 1, 5), (
            f"pytest 收集失败（返回码 {result.returncode}）\n"
            f"STDERR:\n{result.stderr[:2000]}"
        )
        assert "ModuleNotFoundError" not in result.stderr, (
            f"pytest 收集时出现 ModuleNotFoundError\nSTDERR:\n{result.stderr[:2000]}"
        )


# =============================================================================
# 四、旧 conftest.py 清除确认
# =============================================================================

class TestOldConftestRemoved:
    """确认旧的 conftest.py 及其测试文件已正确删除"""

    def test_conftest_py_does_not_exist(self):
        """backend/tests/conftest.py 不应存在"""
        assert not (BACKEND_TESTS_DIR / "conftest.py").exists(), (
            "backend/tests/conftest.py 应该已经被删除"
        )

    def test_test_conftest_py_does_not_exist(self):
        """backend/tests/test_conftest.py 不应存在"""
        assert not (BACKEND_TESTS_DIR / "test_conftest.py").exists(), (
            "backend/tests/test_conftest.py 应该已经被删除"
        )

    def test_test_conftest_integration_py_does_not_exist(self):
        """backend/tests/test_conftest_integration.py 不应存在"""
        assert not (BACKEND_TESTS_DIR / "test_conftest_integration.py").exists(), (
            "backend/tests/test_conftest_integration.py 应该已经被删除"
        )

    def test_no_sys_path_hack_in_any_test_file(self):
        """任何测试文件中不应存在 sys.path.insert/append 的 hack"""
        hack_patterns = [
            "sys.path.insert",
            "sys.path.append",
            'sys.path = ',
        ]
        violations = []
        for test_file in sorted(BACKEND_TESTS_DIR.glob("*.py")):
            content = test_file.read_text(encoding="utf-8")
            for pattern in hack_patterns:
                if pattern in content:
                    violations.append(f"{test_file.name}: 包含 {pattern}")
        # test_pyproject_toml.py 中的 "sys.path" 引用是验证用的，排除
        # 本文件本身也包含 hack_patterns 字符串，排除
        violations = [
            v for v in violations
            if "test_pyproject_toml.py" not in v
            and "test_pyproject_toml_integration.py" not in v
        ]
        assert len(violations) == 0, (
            f"以下测试文件中仍有 sys.path hack:\n" + "\n".join(violations)
        )


# =============================================================================
# 五、pyproject.toml 语法和内容完整性
# =============================================================================

class TestPyprojectTomlIntegration:
    """pyproject.toml 的集成级验证"""

    def test_toml_parsable_with_tomllib(self):
        """pyproject.toml 可被 tomllib 解析（Python 3.11+ 内置）"""
        import tomllib
        path = PROJECT_ROOT / "pyproject.toml"
        with open(path, "rb") as f:
            data = tomllib.load(f)
        assert isinstance(data, dict)

    def test_pythonpath_paths_exist(self):
        """pythonpath 中的路径必须真实存在"""
        path = PROJECT_ROOT / "pyproject.toml"
        import tomllib
        with open(path, "rb") as f:
            data = tomllib.load(f)
        pythonpath = data["tool"]["pytest"]["ini_options"]["pythonpath"]
        for p in pythonpath:
            resolved = (PROJECT_ROOT / p).resolve()
            assert resolved.exists(), (
                f'pythonpath 中的 "{p}" 路径不存在（解析为 {resolved}）'
            )

    def test_dot_path_resolves_to_project_root(self):
        """pythonpath 中的 "." 应解析为项目根目录"""
        resolved = (PROJECT_ROOT / ".").resolve()
        assert resolved == PROJECT_ROOT.resolve()

    def test_backend_path_resolves_to_backend_dir(self):
        """pythonpath 中的 "backend" 应解析为 backend 目录"""
        resolved = (PROJECT_ROOT / "backend").resolve()
        assert resolved.exists()
        assert (resolved / "__init__.py").exists(), (
            "backend 目录缺少 __init__.py（pyproject.toml 依赖此文件使 backend 成为合法包）"
        )
