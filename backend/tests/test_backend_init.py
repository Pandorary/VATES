"""
backend/__init__.py 单元测试
验证 backend 目录是合法的 Python 包，可以被正确导入

pyproject.toml 已配置 pythonpath = [".", "backend"]，
测试代码直接 import 即可，无需 sys.path hack。
"""
import os
from pathlib import Path


class TestBackendInitPy:
    """测试 backend/__init__.py 的存在性和包的合法性"""

    def test_backend_init_py_exists(self):
        """backend/__init__.py 文件必须存在"""
        # 从测试文件位置推断 backend 目录路径
        tests_dir = Path(__file__).resolve().parent  # backend/tests/
        backend_dir = tests_dir.parent  # backend/
        init_file = backend_dir / "__init__.py"
        assert init_file.exists(), f"缺少 {init_file}"
        assert init_file.is_file(), f"{init_file} 不是文件"

    def test_backend_is_regular_package_not_namespace(self):
        """backend 应该是 regular package（有 __init__.py），而非 namespace package

        区分方法：regular package 有 __file__ 属性指向 __init__.py，
        namespace package (PEP 420) 没有 __file__。
        pyproject.toml 已配置 pythonpath = ["."]，可直接 import backend。
        """
        import backend
        # regular package 必须有 __file__
        assert hasattr(backend, "__file__"), (
            "backend 缺少 __file__ 属性 -> 是 namespace package 而非 regular package"
        )
        assert backend.__file__ is not None
        # __file__ 应指向 __init__.py
        assert os.path.basename(backend.__file__) == "__init__.py"

    def test_backend_package_contains_app(self):
        """backend 包应该包含 app 子包"""
        from backend import app
        assert hasattr(app, "__path__"), "backend.app 不是合法的子包"

    def test_backend_package_name_is_backend(self):
        """backend 包的 __package__ 属性应正确"""
        import backend
        assert backend.__package__ == "backend"

    def test_backend_init_empty_or_minimal(self):
        """backend/__init__.py 应为空文件或仅含简单初始化"""
        tests_dir = Path(__file__).resolve().parent
        backend_dir = tests_dir.parent
        init_file = backend_dir / "__init__.py"

        content = init_file.read_text(encoding="utf-8")
        # 不应包含实质性代码（可允许注释和空行）
        non_empty_lines = [
            line.strip()
            for line in content.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        assert len(non_empty_lines) == 0, (
            f"backend/__init__.py 应保持简单/空，但包含代码行: {non_empty_lines}"
        )
