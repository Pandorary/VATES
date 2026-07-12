"""集成测试：个股预测 skill_name 跨模块协作验证。

本测试在真实 SQLite 内存数据库上运行，验证以下跨模块行为：
1. ai_prompts 表有激活模板（含 skill_summary）时 -> predict_stock 响应 skill_name = skill_summary，
   且 skill_name 正确序列化写入 prediction_cache 表
2. ai_prompts 表无激活模板时 -> predict_stock 兜底 skill_name = "默认兜底模板"，写入缓存
3. 缓存命中时 skill_name 随缓存正确返回；旧缓存（无 skill_name）不报错
4. save_prediction 写入 prediction_records.skill_name -> list_predictions 返回 -> get_prediction_detail 返回（全链路真实 DB 读写）
5. 行业预测保存时不传 skill_name -> 记录 skill_name 为空字符串（回归验证）
6. 前后端 skill_name 字段名契约一致性（后端写入字段名 <-> 前端读取字段名）

与 test_predict_stock_skill_name.py 的区别：
- 单测使用 MagicMock 模拟 db，仅验证函数行为
- 集成测试使用真实 SQLite，验证 SQL/ORM/缓存序列化/列顺序等跨层协作
"""
import json
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base
from app.routers.prediction import (
    SavePredictionBody,
    StockPredictionRequest,
    get_prediction_detail,
    list_predictions,
    predict_stock,
    save_prediction,
)
from app.routers import prediction as pred_mod


# --------------------------------------------------------------------------
# 测试夹具：内存 SQLite + 表结构 + 依赖 mock
# --------------------------------------------------------------------------

@pytest_asyncio.fixture
async def memory_db():
    """创建内存 SQLite 数据库并建表"""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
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
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        await session.close()
        await engine.dispose()


@pytest.fixture
def mock_external_deps(monkeypatch):
    """mock 外部依赖：LLM 调用 + 数据引擎采集（仅 mock 网络，保留 DB 交互）"""
    monkeypatch.setattr(pred_mod.settings, "LLM_API_KEY", "fake-key-for-test")

    fetch_mock = AsyncMock(return_value={
        "structured_data": {
            "name": "贵州茅台",
            "code": "600519",
            "latest_price": 1685.50,
        },
        "confidence_label": "高",
        "source_urls": ["http://example.com/quote"],
        "fetch_timestamp": "2026-07-12 10:30:00",
    })
    monkeypatch.setattr(pred_mod, "fetch_stock_data", fetch_mock)

    llm_mock = AsyncMock(return_value={
        "content": "## 模块一：核心结论\n短期看多。"
    })
    monkeypatch.setattr("app.services.llm.chat", llm_mock)

    return {"fetch": fetch_mock, "llm": llm_mock}


async def _insert_active_template(db, scene, skill_summary, skill_detail):
    """向 ai_prompts 表插入一条激活模板"""
    await db.execute(
        text("""INSERT INTO ai_prompts (id, scene, role_name, skill_summary, skill_detail, is_active, is_deleted)
                VALUES (:id, :scene, '管理员', :summary, :detail, 1, 0)"""),
        {"id": f"tpl-{scene}", "scene": scene, "summary": skill_summary, "detail": skill_detail},
    )
    await db.flush()


# --------------------------------------------------------------------------
# 一、predict_stock 命中模板时 skill_name 端到端（真实 DB）
# --------------------------------------------------------------------------

class TestPredictStockSkillNameFromTemplateIntegration:
    """ai_prompts 有激活模板时，skill_name 应从 skill_summary 读取并贯穿到缓存"""

    @pytest.mark.asyncio
    async def test_skill_name_equals_skill_summary(self, memory_db, mock_external_deps):
        """响应 skill_name 应等于 ai_prompts.skill_summary"""
        await _insert_active_template(
            memory_db, "stock_prediction_tomorrow",
            "个股预测-下一交易日",
            "自定义模板 {{query}} {{horizon}} {{data}} {{confidence}}",
        )

        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, memory_db)

        assert resp.code == 0
        assert resp.data["skill_name"] == "个股预测-下一交易日"
        assert resp.data.get("fallback") is not True

    @pytest.mark.asyncio
    async def test_skill_name_written_to_cache_json(self, memory_db, mock_external_deps):
        """skill_name 应序列化写入 prediction_cache.response JSON"""
        await _insert_active_template(
            memory_db, "stock_prediction_tomorrow",
            "我的个股模板",
            "模板 {{query}} {{horizon}} {{data}} {{confidence}}",
        )

        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, memory_db)

        rows = (await memory_db.execute(
            text("SELECT response FROM prediction_cache WHERE query='600519' AND horizon='tomorrow'")
        )).fetchall()
        assert len(rows) == 1
        cached = json.loads(rows[0][0])
        assert cached["skill_name"] == "我的个股模板"

    @pytest.mark.asyncio
    async def test_skill_name_correct_for_each_horizon(self, memory_db, mock_external_deps):
        """三个时段应分别从对应场景模板读取 skill_name"""
        for horizon, summary in [
            ("tomorrow", "个股预测-下一交易日"),
            ("week", "个股预测-一周"),
            ("1m", "个股预测-1个月"),
        ]:
            await _insert_active_template(
                memory_db, f"stock_prediction_{horizon}",
                summary,
                "模板 {{query}} {{horizon}} {{data}} {{confidence}}",
            )

        for horizon, expected in [
            ("tomorrow", "个股预测-下一交易日"),
            ("week", "个股预测-一周"),
            ("1m", "个股预测-1个月"),
        ]:
            mock_external_deps["llm"].reset_mock()
            body = StockPredictionRequest(code="600519", horizon=horizon)
            resp = await predict_stock(body, memory_db)
            assert resp.data["skill_name"] == expected, (
                f"时段 {horizon} skill_name 应为 {expected}"
            )

    @pytest.mark.asyncio
    async def test_skill_detail_used_as_system_prompt(self, memory_db, mock_external_deps):
        """info['skill_detail'] 应作为 system prompt 模板（注入占位符）"""
        await _insert_active_template(
            memory_db, "stock_prediction_tomorrow",
            "我的模板",
            "分析 {{query}} 在 {{horizon}} 数据{{data}} 置信{{confidence}}",
        )

        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, memory_db)

        system_content = mock_external_deps["llm"].call_args.args[0][0]["content"]
        assert "分析" in system_content
        assert "600519" in system_content
        assert "下一交易日" in system_content
        assert "{{query}}" not in system_content


# --------------------------------------------------------------------------
# 二、predict_stock 兜底时 skill_name 端到端（真实 DB）
# --------------------------------------------------------------------------

class TestPredictStockSkillNameFallbackIntegration:
    """ai_prompts 无激活模板时，兜底 skill_name = '默认兜底模板'"""

    @pytest.mark.asyncio
    async def test_fallback_skill_name_is_default(self, memory_db, mock_external_deps):
        """无模板时 skill_name 应为 '默认兜底模板'"""
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, memory_db)

        assert resp.code == 0
        assert resp.data["skill_name"] == "默认兜底模板"
        assert resp.data["fallback"] is True

    @pytest.mark.asyncio
    async def test_fallback_skill_name_written_to_cache(self, memory_db, mock_external_deps):
        """兜底 skill_name 应写入缓存 JSON"""
        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        await predict_stock(body, memory_db)

        rows = (await memory_db.execute(
            text("SELECT response FROM prediction_cache WHERE query='600519'")
        )).fetchall()
        assert len(rows) == 1
        cached = json.loads(rows[0][0])
        assert cached["skill_name"] == "默认兜底模板"
        assert cached["fallback"] is True

    @pytest.mark.asyncio
    async def test_inactive_template_triggers_fallback_skill_name(self, memory_db, mock_external_deps):
        """is_active=0 的模板应触发兜底，skill_name='默认兜底模板'"""
        await memory_db.execute(
            text("""INSERT INTO ai_prompts (id, scene, role_name, skill_summary, skill_detail, is_active, is_deleted)
                    VALUES (:id, 'stock_prediction_tomorrow', '测试', '已停用模板', '内容', 0, 0)"""),
            {"id": "tpl-inactive"},
        )
        await memory_db.flush()

        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, memory_db)
        assert resp.data["skill_name"] == "默认兜底模板"


# --------------------------------------------------------------------------
# 三、缓存命中时 skill_name 兼容性（真实 DB）
# --------------------------------------------------------------------------

class TestCacheHitSkillNameIntegration:
    """缓存命中时 skill_name 随缓存返回，旧缓存不报错"""

    @pytest.mark.asyncio
    async def test_cache_hit_returns_skill_name(self, memory_db, mock_external_deps):
        """第二次请求命中缓存，skill_name 应与首次一致"""
        await _insert_active_template(
            memory_db, "stock_prediction_tomorrow",
            "缓存模板名",
            "模板 {{query}} {{horizon}} {{data}} {{confidence}}",
        )

        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        first = await predict_stock(body, memory_db)
        assert first.data["skill_name"] == "缓存模板名"
        assert first.data["cached"] is False

        mock_external_deps["llm"].reset_mock()
        second = await predict_stock(body, memory_db)
        assert second.data["cached"] is True
        assert second.data["skill_name"] == "缓存模板名"
        assert not mock_external_deps["llm"].called, "缓存命中不应调用 LLM"

    @pytest.mark.asyncio
    async def test_old_cache_without_skill_name_no_error(self, memory_db, mock_external_deps):
        """旧缓存（无 skill_name 字段）命中时不报错，返回 None"""
        # 手动插入一条旧格式缓存
        old_response = json.dumps({
            "content": "旧报告",
            "confidence": "高",
            # 故意不含 skill_name
        }, ensure_ascii=False)
        await memory_db.execute(
            text("""INSERT INTO prediction_cache (id, query, horizon, response, search_date)
                    VALUES (:id, '600519', 'tomorrow', :resp, :today)"""),
            {"id": "old-cache-1", "resp": old_response, "today": date.today()},
        )
        await memory_db.flush()

        body = StockPredictionRequest(code="600519", horizon="tomorrow")
        resp = await predict_stock(body, memory_db)
        assert resp.data["cached"] is True
        assert resp.data.get("skill_name") is None, "旧缓存无 skill_name 应返回 None"
        assert not mock_external_deps["llm"].called, "缓存命中不应调用 LLM"


# --------------------------------------------------------------------------
# 四、save -> list -> detail 全链路 skill_name（真实 DB 读写）
# --------------------------------------------------------------------------

class TestSaveListDetailSkillNameIntegration:
    """save_prediction 写入 -> list_predictions 返回 -> get_prediction_detail 返回 全链路"""

    @pytest.mark.asyncio
    async def test_save_with_skill_name_stored_in_db(self, memory_db):
        """save_prediction 应将 skill_name 写入 prediction_records 表"""
        body = SavePredictionBody(
            type="stock", code="600519", name="贵州茅台",
            horizon="tomorrow", content="预测内容", confidence="高",
            skill_name="个股预测-下一交易日",
        )
        resp = await save_prediction(body, memory_db)
        new_id = resp.data["id"]

        rows = (await memory_db.execute(
            text("SELECT skill_name FROM prediction_records WHERE id=:id"),
            {"id": new_id},
        )).fetchone()
        assert rows is not None
        assert rows[0] == "个股预测-下一交易日"

    @pytest.mark.asyncio
    async def test_save_without_skill_name_defaults_empty(self, memory_db):
        """不传 skill_name 时，DB 中应默认为空字符串"""
        body = SavePredictionBody(
            type="stock", code="000001", name="平安银行",
            horizon="week", content="内容", confidence="中",
        )
        resp = await save_prediction(body, memory_db)
        new_id = resp.data["id"]

        rows = (await memory_db.execute(
            text("SELECT skill_name FROM prediction_records WHERE id=:id"),
            {"id": new_id},
        )).fetchone()
        assert rows is not None
        assert rows[0] == "" or rows[0] is None

    @pytest.mark.asyncio
    async def test_list_returns_skill_name(self, memory_db):
        """list_predictions 应返回 skill_name 字段"""
        # 插入两条记录
        for i, (code, name, skill) in enumerate([
            ("600519", "贵州茅台", "个股预测-下一交易日"),
            ("000001", "平安银行", ""),
        ]):
            body = SavePredictionBody(
                type="stock", code=code, name=name,
                horizon="tomorrow", content=f"内容{i}", confidence="高",
                skill_name=skill,
            )
            await save_prediction(body, memory_db)

        resp = await list_predictions(type="stock", db=memory_db)
        items = resp.data
        assert len(items) == 2
        skill_names = {item["skill_name"] for item in items}
        assert "个股预测-下一交易日" in skill_names
        assert "" in skill_names

    @pytest.mark.asyncio
    async def test_detail_returns_skill_name(self, memory_db):
        """get_prediction_detail 应返回 skill_name 字段"""
        body = SavePredictionBody(
            type="stock", code="600519", name="贵州茅台",
            horizon="tomorrow", content="预测内容", confidence="高",
            skill_name="我的模板",
        )
        save_resp = await save_prediction(body, memory_db)
        new_id = save_resp.data["id"]

        detail_resp = await get_prediction_detail(new_id, db=memory_db)
        assert detail_resp.code == 0
        assert detail_resp.data["skill_name"] == "我的模板"

    @pytest.mark.asyncio
    async def test_detail_skill_name_empty_when_not_provided(self, memory_db):
        """保存时未传 skill_name，详情查询也应返回空字符串"""
        body = SavePredictionBody(
            type="industry", code="", name="白酒",
            horizon="short_long", content="行业内容", confidence="高",
        )
        save_resp = await save_prediction(body, memory_db)
        new_id = save_resp.data["id"]

        detail_resp = await get_prediction_detail(new_id, db=memory_db)
        assert detail_resp.code == 0
        assert detail_resp.data["skill_name"] == "" or detail_resp.data["skill_name"] is None

    @pytest.mark.asyncio
    async def test_save_list_detail_column_index_consistency(self, memory_db):
        """save -> list -> detail 全链路 skill_name 列索引一致"""
        body = SavePredictionBody(
            type="stock", code="600519", name="贵州茅台",
            horizon="tomorrow", content="内容", confidence="高",
            skill_name="索引一致性模板",
        )
        save_resp = await save_prediction(body, memory_db)
        new_id = save_resp.data["id"]

        # list 返回
        list_resp = await list_predictions(type="stock", db=memory_db)
        list_item = [i for i in list_resp.data if i["id"] == new_id][0]
        assert list_item["skill_name"] == "索引一致性模板"

        # detail 返回
        detail_resp = await get_prediction_detail(new_id, db=memory_db)
        assert detail_resp.data["skill_name"] == "索引一致性模板"

    @pytest.mark.asyncio
    async def test_industry_save_without_skill_name_regression(self, memory_db):
        """行业预测保存不传 skill_name -> 不报错，记录可查询（回归）"""
        body = SavePredictionBody(
            type="industry", code="", name="白酒",
            horizon="short_long", content="行业预测内容", confidence="高",
        )
        resp = await save_prediction(body, memory_db)
        assert resp.code == 0

        list_resp = await list_predictions(type="industry", db=memory_db)
        assert len(list_resp.data) == 1
        assert list_resp.data[0]["name"] == "白酒"


# --------------------------------------------------------------------------
# 五、前后端 skill_name 字段名契约一致性（跨模块静态契约验证）
# --------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PREDICTION_PY = PROJECT_ROOT / "backend" / "app" / "routers" / "prediction.py"
AI_PREDICTION_TSX = PROJECT_ROOT / "frontend" / "src" / "pages" / "AIPrediction.tsx"
PREDICTION_TRACK_TSX = PROJECT_ROOT / "frontend" / "src" / "pages" / "PredictionTrack.tsx"
API_TS = PROJECT_ROOT / "frontend" / "src" / "services" / "api.ts"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class TestSkillNameFrontendBackendContract:
    """后端返回/接收的 skill_name 字段名应与前端读取/传递的严格一致"""

    def test_backend_predict_stock_writes_skill_name(self):
        """后端 predict_stock response_data 应写入 'skill_name' 字段"""
        source = _read(PREDICTION_PY)
        assert '"skill_name"' in source or "'skill_name'" in source

    def test_frontend_ai_prediction_reads_skill_name(self):
        """前端 AIPrediction.tsx 应读取 data.skill_name"""
        source = _read(AI_PREDICTION_TSX)
        assert "data.skill_name" in source, (
            "AIPrediction.tsx 未读取 data.skill_name（与后端字段名不一致）"
        )

    def test_frontend_ai_prediction_passes_skill_name_to_save(self):
        """前端 handleSave 应将 skill_name 传递给 savePrediction"""
        source = _read(AI_PREDICTION_TSX)
        assert "skill_name: skillName" in source, (
            "AIPrediction.tsx handleSave 未传递 skill_name: skillName"
        )

    def test_api_save_prediction_type_has_skill_name(self):
        """api.ts savePrediction 参数类型应包含 skill_name"""
        source = _read(API_TS)
        assert "skill_name" in source, "api.ts savePrediction 类型未包含 skill_name"

    def test_backend_save_body_has_skill_name(self):
        """后端 SavePredictionBody 应有 skill_name 字段"""
        source = _read(PREDICTION_PY)
        assert "skill_name" in source

    def test_backend_list_returns_skill_name(self):
        """后端 list_predictions 响应应包含 skill_name"""
        source = _read(PREDICTION_PY)
        # list_predictions 函数体内应有 skill_name
        assert "skill_name" in source

    def test_frontend_track_reads_skill_name(self):
        """前端 PredictionTrack.tsx 应读取 item.skill_name"""
        source = _read(PREDICTION_TRACK_TSX)
        assert "item.skill_name" in source, (
            "PredictionTrack.tsx 未读取 item.skill_name（与后端字段名不一致）"
        )

    def test_field_name_chain_no_drift(self):
        """字段名在整条链路上不应漂移

        链路：
          后端 response_data["skill_name"]
            -> AIPrediction.tsx 读取 data.skill_name -> setSkillName
            -> handleSave 传递 skill_name: skillName
            -> save_prediction 写入 prediction_records.skill_name
            -> list_predictions / get_prediction_detail 返回 skill_name
            -> PredictionTrack.tsx 读取 item.skill_name 渲染
        """
        backend = _read(PREDICTION_PY)
        ai = _read(AI_PREDICTION_TSX)
        api_ts = _read(API_TS)
        track = _read(PREDICTION_TRACK_TSX)

        # 后端写入
        assert "skill_name" in backend
        # 前端实时页读取
        assert "data.skill_name" in ai
        # 前端实时页保存传递
        assert "skill_name: skillName" in ai
        # api.ts 类型声明
        assert "skill_name" in api_ts
        # 前端记录页读取
        assert "item.skill_name" in track


# --------------------------------------------------------------------------
# 六、init_db 迁移与 predict_stock 协作（真实旧表迁移后可正常使用）
# --------------------------------------------------------------------------

class TestMigrationAndPredictionIntegration:
    """init_db 迁移后，prediction_records 表 skill_name 列可正常读写"""

    @pytest.mark.asyncio
    async def test_old_schema_migrated_then_save_reads_skill_name(self, monkeypatch):
        """旧表（无 skill_name）经 init_db 迁移后，save/list 可正常读写 skill_name"""
        from app.database import init_db

        engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
        # 导入所有模型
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

        # 手动建旧表（无 skill_name）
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

        monkeypatch.setattr("app.database.engine", engine)
        await init_db()

        # 迁移后列应存在
        async with engine.connect() as conn:
            result = await conn.execute(text("PRAGMA table_info(prediction_records)"))
            columns = [row[1] for row in result.fetchall()]
        assert "skill_name" in columns

        # 用迁移后的表做 save -> list 全链路
        factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        session = factory()
        try:
            body = SavePredictionBody(
                type="stock", code="600519", name="贵州茅台",
                horizon="tomorrow", content="内容", confidence="高",
                skill_name="迁移后模板",
            )
            save_resp = await save_prediction(body, session)
            new_id = save_resp.data["id"]

            list_resp = await list_predictions(type="stock", db=session)
            items = [i for i in list_resp.data if i["id"] == new_id]
            assert len(items) == 1
            assert items[0]["skill_name"] == "迁移后模板"
        finally:
            await session.close()
            await engine.dispose()
