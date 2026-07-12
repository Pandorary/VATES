"""
TDD 测试：save_prediction 存储 + list/detail 查询返回 skill_name

验证 backend/app/routers/prediction.py：
1. SavePredictionBody 新增 skill_name: str = Field(default="")
2. save_prediction 的 INSERT INTO prediction_records 加 skill_name 列和参数
3. list_predictions 的 SELECT 加 skill_name，响应 item 加该字段
4. get_prediction_detail 的 SELECT 加 skill_name，响应加该字段
"""
import inspect
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.routers import prediction as pred_mod
from app.routers.prediction import (
    SavePredictionBody,
    save_prediction,
    list_predictions,
    get_prediction_detail,
)


# --------------------------------------------------------------------------
# 一、SavePredictionBody 新增 skill_name 字段
# --------------------------------------------------------------------------

class TestSavePredictionBodySkillNameField:
    """SavePredictionBody 应有 skill_name 字段"""

    def test_skill_name_field_exists(self):
        assert "skill_name" in SavePredictionBody.model_fields, (
            "SavePredictionBody 应包含 skill_name 字段"
        )

    def test_skill_name_field_type_is_str(self):
        field = SavePredictionBody.model_fields["skill_name"]
        # annotation 为 str
        assert field.annotation is str, (
            "skill_name 字段类型应为 str"
        )

    def test_skill_name_field_default_is_empty_string(self):
        field = SavePredictionBody.model_fields["skill_name"]
        assert field.default == "", (
            "skill_name 字段默认值应为空字符串"
        )

    def test_skill_name_in_source_with_field(self):
        source = inspect.getsource(SavePredictionBody)
        assert "skill_name" in source
        assert "Field" in source

    def test_skill_name_default_empty_in_source(self):
        source = inspect.getsource(SavePredictionBody)
        assert 'default=""' in source, (
            "skill_name 应使用 Field(default=\"\")"
        )

    def test_body_construction_without_skill_name(self):
        """不传 skill_name 时默认为空字符串"""
        body = SavePredictionBody(name="贵州茅台", content="预测内容")
        assert body.skill_name == ""

    def test_body_construction_with_skill_name(self):
        """传 skill_name 时正确赋值"""
        body = SavePredictionBody(
            name="贵州茅台", content="预测内容", skill_name="我的个股模板"
        )
        assert body.skill_name == "我的个股模板"


# --------------------------------------------------------------------------
# 二、save_prediction 的 INSERT 加 skill_name 列和参数
# --------------------------------------------------------------------------

class TestSavePredictionInsertSkillNameSource:
    """save_prediction 源码静态分析：INSERT 包含 skill_name"""

    def test_insert_has_skill_name_column(self):
        source = inspect.getsource(save_prediction)
        # INSERT INTO prediction_records 语句应包含 skill_name 列
        assert "skill_name" in source, (
            "save_prediction 的 INSERT 语句应包含 skill_name 列"
        )

    def test_insert_column_list_contains_skill_name(self):
        source = inspect.getsource(save_prediction)
        # 找到 INSERT INTO prediction_records 行
        assert "INSERT INTO prediction_records" in source
        # 列定义部分应包含 skill_name
        insert_start = source.index("INSERT INTO prediction_records")
        # 取 INSERT 到 VALUES 之间的片段
        values_pos = source.index("VALUES", insert_start)
        columns_fragment = source[insert_start:values_pos]
        assert "skill_name" in columns_fragment, (
            "INSERT 的列清单应包含 skill_name"
        )

    def test_insert_values_has_skill_name_param(self):
        source = inspect.getsource(save_prediction)
        insert_start = source.index("INSERT INTO prediction_records")
        # 取整个 INSERT 语句片段（到下一对括号结束）
        stmt_end = source.index(")", source.index("VALUES", insert_start))
        stmt_fragment = source[insert_start:stmt_end]
        assert ":skill_name" in stmt_fragment or ":skill" in stmt_fragment, (
            "INSERT 的 VALUES 应包含 :skill_name 参数占位符"
        )

    def test_insert_params_dict_has_skill_name(self):
        source = inspect.getsource(save_prediction)
        # 参数字典应包含 skill_name 键
        assert "skill_name" in source


class TestSavePredictionInsertSkillNameDynamic:
    """save_prediction 动态行为：INSERT 传入 skill_name"""

    @pytest.fixture
    def mock_db_env(self, monkeypatch):
        """mock save_prediction 的 DB 依赖，避免存储上限检查阻塞"""
        # count_row.fetchone()[0] 返回 0（未达上限）
        count_result = MagicMock()
        count_result.fetchone.return_value = [0]

        db = MagicMock()
        # 第一次 execute 用于 count，后续用于 INSERT data_snapshots 等
        db.execute = AsyncMock(return_value=count_result)
        db.flush = AsyncMock()

        return db

    @pytest.mark.asyncio
    async def test_insert_call_includes_skill_name_param(self, mock_db_env):
        """save_prediction 调用时，INSERT 参数应包含 skill_name"""
        db = mock_db_env
        body = SavePredictionBody(
            name="贵州茅台",
            content="预测内容",
            skill_name="我的个股模板",
        )
        await save_prediction(body, db)

        # 遍历所有 execute 调用，找到 INSERT INTO prediction_records 的那次
        execute_calls = db.execute.call_args_list
        assert len(execute_calls) >= 2, "应至少有 2 次 execute（count + insert）"

        found_skill_name_in_insert = False
        for call in execute_calls:
            args, kwargs = call.args, call.kwargs
            sql_obj = args[0] if args else kwargs.get("text")
            sql_text = str(sql_obj)
            if "INSERT INTO prediction_records" in sql_text:
                params = args[1] if len(args) > 1 else kwargs.get("parameters", {})
                assert "skill_name" in params, (
                    "INSERT INTO prediction_records 的参数应包含 skill_name"
                )
                assert params["skill_name"] == "我的个股模板", (
                    "skill_name 参数值应等于 body.skill_name"
                )
                found_skill_name_in_insert = True
                break

        assert found_skill_name_in_insert, (
            "未找到 INSERT INTO prediction_records 的 execute 调用"
        )

    @pytest.mark.asyncio
    async def test_insert_skill_name_defaults_to_empty(self, mock_db_env):
        """body 未传 skill_name 时，INSERT 参数 skill_name 应为空字符串"""
        db = mock_db_env
        body = SavePredictionBody(name="贵州茅台", content="预测内容")
        await save_prediction(body, db)

        execute_calls = db.execute.call_args_list
        for call in execute_calls:
            args, kwargs = call.args, call.kwargs
            sql_obj = args[0] if args else kwargs.get("text")
            sql_text = str(sql_obj)
            if "INSERT INTO prediction_records" in sql_text:
                params = args[1] if len(args) > 1 else kwargs.get("parameters", {})
                assert params.get("skill_name") == "", (
                    "未传 skill_name 时，INSERT 参数应为空字符串"
                )
                return

        pytest.fail("未找到 INSERT INTO prediction_records 调用")

    @pytest.mark.asyncio
    async def test_insert_sql_has_skill_name_column_and_placeholder(self, mock_db_env):
        """INSERT SQL 文本应同时包含 skill_name 列名和 :skill_name 占位符"""
        db = mock_db_env
        body = SavePredictionBody(name="贵州茅台", content="预测内容", skill_name="X")
        await save_prediction(body, db)

        execute_calls = db.execute.call_args_list
        for call in execute_calls:
            args, kwargs = call.args, call.kwargs
            sql_obj = args[0] if args else kwargs.get("text")
            sql_text = str(sql_obj)
            if "INSERT INTO prediction_records" in sql_text:
                assert "skill_name" in sql_text, (
                    "INSERT SQL 列清单应包含 skill_name"
                )
                assert ":skill_name" in sql_text, (
                    "INSERT SQL VALUES 应包含 :skill_name 占位符"
                )
                return

        pytest.fail("未找到 INSERT INTO prediction_records 调用")


# --------------------------------------------------------------------------
# 三、list_predictions 的 SELECT 加 skill_name，响应 item 加该字段
# --------------------------------------------------------------------------

class TestListPredictionsSkillNameSource:
    """list_predictions 源码静态分析：SELECT 包含 skill_name"""

    def test_select_has_skill_name(self):
        source = inspect.getsource(list_predictions)
        assert "skill_name" in source, (
            "list_predictions 的 SELECT 应包含 skill_name"
        )

    def test_select_column_list_contains_skill_name(self):
        source = inspect.getsource(list_predictions)
        # SELECT ... FROM prediction_records 片段应包含 skill_name
        select_pos = source.index("SELECT")
        from_pos = source.index("FROM prediction_records", select_pos)
        columns_fragment = source[select_pos:from_pos]
        assert "skill_name" in columns_fragment, (
            "SELECT 列清单应包含 skill_name"
        )

    def test_response_item_has_skill_name(self):
        source = inspect.getsource(list_predictions)
        # items.append 字典中应有 skill_name 键
        assert '"skill_name"' in source or "'skill_name'" in source, (
            "list_predictions 响应 item 应包含 skill_name 字段"
        )


class TestListPredictionsSkillNameDynamic:
    """list_predictions 动态行为：返回的 item 包含 skill_name"""

    @pytest.fixture
    def mock_db_with_rows(self):
        """mock db.execute 返回带 skill_name 列的行"""
        # 行结构：id, type, code, name, horizon, prediction_content,
        #          confidence_label, status, created_at, skill_name
        rows = [
            (
                "uuid-1", "stock", "600519", "贵州茅台",
                "tomorrow", "预测内容1", "高", "tracking",
                "2026-07-12 10:00:00", "我的个股模板",
            ),
            (
                "uuid-2", "stock", "000001", "平安银行",
                "week", "预测内容2", "中", "tracking",
                "2026-07-12 11:00:00", "",
            ),
        ]
        result = MagicMock()
        result.fetchall.return_value = rows

        db = MagicMock()
        db.execute = AsyncMock(return_value=result)
        return db, rows

    @pytest.mark.asyncio
    async def test_response_items_include_skill_name(self, mock_db_with_rows):
        db, rows = mock_db_with_rows
        resp = await list_predictions(db=db)
        items = resp.data
        assert isinstance(items, list)
        assert len(items) == 2
        assert items[0]["skill_name"] == "我的个股模板"
        assert items[1]["skill_name"] == ""

    @pytest.mark.asyncio
    async def test_response_items_contain_skill_name_key(self, mock_db_with_rows):
        db, rows = mock_db_with_rows
        resp = await list_predictions(db=db)
        for item in resp.data:
            assert "skill_name" in item, (
                "每个 item 应包含 skill_name 键"
            )

    @pytest.mark.asyncio
    async def test_select_sql_text_contains_skill_name(self, mock_db_with_rows):
        db, _ = mock_db_with_rows
        await list_predictions(db=db)
        call = db.execute.call_args
        sql_text = str(call.args[0] if call.args else call.kwargs.get("text"))
        assert "skill_name" in sql_text, (
            "SELECT SQL 文本应包含 skill_name 列"
        )

    @pytest.mark.asyncio
    async def test_skill_name_corresponds_to_correct_column_index(self, mock_db_with_rows):
        """skill_name 应映射到 SELECT 列清单中的正确位置（最后一列）"""
        db, rows = mock_db_with_rows
        resp = await list_predictions(db=db)
        # 第一条 row 的最后一列是 "我的个股模板"
        assert resp.data[0]["skill_name"] == rows[0][-1]
        assert resp.data[1]["skill_name"] == rows[1][-1]


# --------------------------------------------------------------------------
# 四、get_prediction_detail 的 SELECT 加 skill_name，响应加该字段
# --------------------------------------------------------------------------

class TestGetPredictionDetailSkillNameSource:
    """get_prediction_detail 源码静态分析：SELECT 包含 skill_name"""

    def test_select_has_skill_name(self):
        source = inspect.getsource(get_prediction_detail)
        assert "skill_name" in source, (
            "get_prediction_detail 的 SELECT 应包含 skill_name"
        )

    def test_select_column_list_contains_skill_name(self):
        source = inspect.getsource(get_prediction_detail)
        # 主查询 SELECT ... FROM prediction_records
        select_pos = source.index("SELECT")
        from_pos = source.index("FROM prediction_records", select_pos)
        columns_fragment = source[select_pos:from_pos]
        assert "skill_name" in columns_fragment, (
            "SELECT 列清单应包含 skill_name"
        )

    def test_response_has_skill_name(self):
        source = inspect.getsource(get_prediction_detail)
        assert '"skill_name"' in source or "'skill_name'" in source, (
            "get_prediction_detail 响应应包含 skill_name 字段"
        )


class TestGetPredictionDetailSkillNameDynamic:
    """get_prediction_detail 动态行为：响应包含 skill_name"""

    @pytest.fixture
    def mock_db_with_detail(self):
        """mock db 返回主记录 + 空快照 + 空复盘"""
        # 主行结构：id, type, code, name, horizon, prediction_content,
        #           confidence_label, status, created_at, skill_name
        main_row = (
            "uuid-1", "stock", "600519", "贵州茅台",
            "tomorrow", "预测内容", "高", "tracking",
            "2026-07-12 10:00:00", "我的个股模板",
        )
        main_result = MagicMock()
        main_result.fetchone.return_value = main_row

        # 数据快照查询返回 None
        snap_result = MagicMock()
        snap_result.fetchone.return_value = None

        # 复盘记录查询返回空
        review_result = MagicMock()
        review_result.fetchall.return_value = []

        db = MagicMock()
        # 按调用顺序：主查询 -> 快照 -> 复盘
        db.execute = AsyncMock(side_effect=[main_result, snap_result, review_result])
        return db, main_row

    @pytest.mark.asyncio
    async def test_response_includes_skill_name(self, mock_db_with_detail):
        db, main_row = mock_db_with_detail
        resp = await get_prediction_detail("uuid-1", db=db)
        assert resp.code == 0
        assert resp.data["skill_name"] == "我的个股模板"

    @pytest.mark.asyncio
    async def test_response_skill_name_key_present(self, mock_db_with_detail):
        db, _ = mock_db_with_detail
        resp = await get_prediction_detail("uuid-1", db=db)
        assert "skill_name" in resp.data, (
            "detail 响应应包含 skill_name 键"
        )

    @pytest.mark.asyncio
    async def test_skill_name_maps_to_last_column(self, mock_db_with_detail):
        """skill_name 应映射到主查询 SELECT 的最后一列"""
        db, main_row = mock_db_with_detail
        resp = await get_prediction_detail("uuid-1", db=db)
        assert resp.data["skill_name"] == main_row[-1]

    @pytest.mark.asyncio
    async def test_select_sql_text_contains_skill_name(self, mock_db_with_detail):
        db, _ = mock_db_with_detail
        await get_prediction_detail("uuid-1", db=db)
        first_call = db.execute.call_args_list[0]
        sql_text = str(first_call.args[0] if first_call.args else first_call.kwargs.get("text"))
        assert "skill_name" in sql_text, (
            "主查询 SQL 文本应包含 skill_name"
        )

    @pytest.mark.asyncio
    async def test_skill_name_empty_when_not_provided(self):
        """主记录 skill_name 为空字符串时响应也应为空字符串"""
        main_row = (
            "uuid-2", "stock", "000001", "平安银行",
            "week", "内容", "中", "tracking",
            "2026-07-12 11:00:00", "",
        )
        main_result = MagicMock()
        main_result.fetchone.return_value = main_row
        snap_result = MagicMock()
        snap_result.fetchone.return_value = None
        review_result = MagicMock()
        review_result.fetchall.return_value = []

        db = MagicMock()
        db.execute = AsyncMock(side_effect=[main_result, snap_result, review_result])

        resp = await get_prediction_detail("uuid-2", db=db)
        assert resp.data["skill_name"] == ""


# --------------------------------------------------------------------------
# 五、回归保障：list/detail 的 skill_name 索引一致性
# --------------------------------------------------------------------------

class TestSkillNameIndexConsistency:
    """确保 list 和 detail 的 SELECT 列顺序一致，skill_name 都在末尾"""

    def test_list_and_detail_both_have_skill_name(self):
        list_src = inspect.getsource(list_predictions)
        detail_src = inspect.getsource(get_prediction_detail)
        assert "skill_name" in list_src
        assert "skill_name" in detail_src

    def test_list_select_does_not_break_existing_columns(self):
        """list_predictions 仍应查询原有列"""
        source = inspect.getsource(list_predictions)
        for col in ["id", "type", "code", "name", "horizon",
                    "prediction_content", "confidence_label", "status", "created_at"]:
            assert col in source, f"list_predictions SELECT 应保留原有列: {col}"

    def test_detail_select_does_not_break_existing_columns(self):
        """get_prediction_detail 仍应查询原有列"""
        source = inspect.getsource(get_prediction_detail)
        for col in ["id", "type", "code", "name", "horizon",
                    "prediction_content", "confidence_label", "status", "created_at"]:
            assert col in source, f"get_prediction_detail SELECT 应保留原有列: {col}"
