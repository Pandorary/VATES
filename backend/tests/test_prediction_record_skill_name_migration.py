"""
TDD 测试：PredictionRecord 模型新增 skill_name 字段 + init_db 迁移

验证：
1. PredictionRecord 有 skill_name 列（String(50), default=""）
2. init_db() 在 create_all 后执行 PRAGMA table_info 检查
3. skill_name 不存在时执行 ALTER TABLE ADD COLUMN skill_name VARCHAR(50)
4. 迁移幂等：多次执行不报错
"""
import inspect

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.database import Base, init_db
from app.models.prediction import PredictionRecord


# --------------------------------------------------------------------------
# 一、模型字段规范
# --------------------------------------------------------------------------

class TestPredictionRecordSkillNameColumn:
    """PredictionRecord.skill_name 字段存在性与规范"""

    def test_skill_name_attr_exists(self):
        assert hasattr(PredictionRecord, "skill_name"), (
            "PredictionRecord 应有 skill_name 属性"
        )

    def test_skill_name_column_exists_in_table(self):
        col = PredictionRecord.__table__.columns.get("skill_name")
        assert col is not None, "prediction_records 表应有 skill_name 列"

    def test_skill_name_column_type_is_string50(self):
        col = PredictionRecord.__table__.columns.get("skill_name")
        assert col is not None
        assert col.type.length == 50, "skill_name 应为 String(50)"

    def test_skill_name_default_is_empty_string(self):
        col = PredictionRecord.__table__.columns.get("skill_name")
        assert col is not None
        assert col.default is not None, "skill_name 应有 default"
        assert col.default.arg == "", "skill_name default 应为空字符串"

    def test_skill_name_in_source(self):
        source = inspect.getsource(PredictionRecord)
        assert "skill_name" in source
        assert "String(50)" in source


# --------------------------------------------------------------------------
# 二、init_db 源码层面包含迁移逻辑
# --------------------------------------------------------------------------

class TestInitDbMigrationSource:
    """init_db 源码静态分析：迁移逻辑存在且顺序正确"""

    def test_init_db_has_pragma_check(self):
        source = inspect.getsource(init_db)
        assert "PRAGMA table_info(prediction_records)" in source, (
            "init_db 应使用 PRAGMA table_info(prediction_records) 检查列"
        )

    def test_init_db_has_alter_table(self):
        source = inspect.getsource(init_db)
        assert "ALTER TABLE prediction_records ADD COLUMN skill_name VARCHAR(50)" in source, (
            "init_db 应执行 ALTER TABLE 添加 skill_name 列"
        )

    def test_init_db_alter_after_create_all(self):
        source = inspect.getsource(init_db)
        assert "create_all" in source
        assert "ALTER TABLE" in source
        create_all_idx = source.index("create_all")
        alter_idx = source.index("ALTER TABLE")
        assert alter_idx > create_all_idx, "ALTER TABLE 应在 create_all 之后"

    def test_init_db_has_skill_name_check_logic(self):
        source = inspect.getsource(init_db)
        assert "skill_name" in source, "init_db 应包含 skill_name 迁移逻辑"


# --------------------------------------------------------------------------
# 三、迁移行为：幂等性（真实内存 SQLite）
# --------------------------------------------------------------------------

@pytest_asyncio.fixture
async def memory_engine_with_old_schema():
    """内存 SQLite，手动建旧表（无 skill_name），模拟需迁移场景。

    create_all 会跳过已存在的 prediction_records 表，从而保留旧 schema
    供迁移逻辑处理。
    """
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    # 导入所有模型以注册到 Base.metadata
    import app.models.stock  # noqa: F401
    import app.models.news  # noqa: F401
    import app.models.user  # noqa: F401
    import app.models.ai  # noqa: F401
    import app.models.chat_cache  # noqa: F401
    import app.models.holding  # noqa: F401
    import app.models.tracking  # noqa: F401
    import app.models.user_config  # noqa: F401
    import app.models.prediction  # noqa: F401
    import app.models.sector  # noqa: F401

    # 手动建 prediction_records 旧表（无 skill_name 列）
    async with engine.begin() as conn:
        await conn.execute(text("""
            CREATE TABLE prediction_records (
                id VARCHAR(36) PRIMARY KEY,
                user_id INTEGER NOT NULL DEFAULT 1,
                type VARCHAR(10) NOT NULL,
                code VARCHAR(10) DEFAULT '',
                name VARCHAR(50) NOT NULL,
                horizon VARCHAR(20) DEFAULT '',
                prediction_content TEXT NOT NULL DEFAULT '',
                confidence_label VARCHAR(10) DEFAULT '',
                status VARCHAR(20) DEFAULT 'tracking',
                is_deleted BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
    yield engine


async def _get_columns(engine, table_name="prediction_records"):
    """获取表的列名列表"""
    async with engine.connect() as conn:
        result = await conn.execute(text(f"PRAGMA table_info({table_name})"))
        return [row[1] for row in result.fetchall()]


class TestInitDbMigrationBehavior:
    """迁移行为测试：真实 SQLite 内存库"""

    @pytest.mark.asyncio
    async def test_migration_adds_skill_name_when_missing(
        self, memory_engine_with_old_schema, monkeypatch
    ):
        """旧表无 skill_name 时，init_db 应添加该列"""
        engine = memory_engine_with_old_schema
        monkeypatch.setattr("app.database.engine", engine)

        await init_db()

        columns = await _get_columns(engine)
        assert "skill_name" in columns, "迁移后应存在 skill_name 列"

    @pytest.mark.asyncio
    async def test_migration_idempotent_multiple_runs(
        self, memory_engine_with_old_schema, monkeypatch
    ):
        """多次调用 init_db 不报错（幂等）"""
        engine = memory_engine_with_old_schema
        monkeypatch.setattr("app.database.engine", engine)

        await init_db()
        await init_db()
        await init_db()  # 第三次确保幂等

        columns = await _get_columns(engine)
        assert "skill_name" in columns

    @pytest.mark.asyncio
    async def test_migration_no_duplicate_column_when_already_exists(
        self, memory_engine_with_old_schema, monkeypatch
    ):
        """列已存在时，init_db 不应重复添加"""
        engine = memory_engine_with_old_schema
        # 先手动加列，模拟已迁移状态
        async with engine.begin() as conn:
            await conn.execute(
                text("ALTER TABLE prediction_records ADD COLUMN skill_name VARCHAR(50)")
            )
        monkeypatch.setattr("app.database.engine", engine)

        await init_db()

        columns = await _get_columns(engine)
        assert columns.count("skill_name") == 1, "不应重复添加 skill_name 列"

    @pytest.mark.asyncio
    async def test_migration_skill_name_default_empty(
        self, memory_engine_with_old_schema, monkeypatch
    ):
        """迁移添加的列默认值应为空字符串（可插入空值）"""
        engine = memory_engine_with_old_schema
        monkeypatch.setattr("app.database.engine", engine)

        await init_db()

        # 插入一条记录，不指定 skill_name，验证可空/默认
        async with engine.begin() as conn:
            await conn.execute(text(
                "INSERT INTO prediction_records (id, user_id, type, name) "
                "VALUES ('test-1', 1, 'stock', '测试标的')"
            ))
            result = await conn.execute(
                text("SELECT skill_name FROM prediction_records WHERE id='test-1'")
            )
            row = result.fetchone()
        assert row is not None
        # SQLite 中未设值的 VARCHAR 列返回 None 或空字符串
        assert row[0] is None or row[0] == ""
