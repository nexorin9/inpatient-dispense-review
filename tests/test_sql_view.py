"""T1 只读 SQL 视图适配器测试：连不上 / 字段改名 / 编码错 / 无权限四失败路径。"""

from __future__ import annotations

import pytest

from inp_review.adapters.base import AdapterError, ErrorCode
from inp_review.adapters.sql_view import SqlViewSource

GOOD = [{"ENCOUNTER_NO": "E1", "ORDER_NO": "O1", "DRUG_CODE": "D1", "DRUG_NAME": "药",
         "SPEC": "1ml", "DOSE": "10", "DOSE_UNIT": "mg", "ROUTE": "静注", "QTY": "1",
         "QTY_UNIT": "支", "DAYS": "1", "FREQ_CODE": "qd", "USAGE_TEXT": "静注10mg",
         "ORDER_TIME": "2026-11-21 07:10", "DOCTOR_CODE": "DOC", "WARD_CODE": "W", "REMARK": "占位"}]


def test_normal_path():
    src = SqlViewSource(execute=lambda _sql: GOOD)
    rows = src.fetch_orders("B1")
    assert len(rows) == 1
    assert rows[0].order_no == "O1" and rows[0].drug_code == "D1"
    assert rows[0].source_row_no == 1


def test_connect_failure():
    src = SqlViewSource(execute=lambda _: GOOD, connect_ok=False)
    with pytest.raises(AdapterError) as e:
        src.fetch_orders("B1")
    assert e.value.code is ErrorCode.CONNECT_FAILED


def test_field_rename_lists_missing_columns():
    renamed = [{("ENCOUNTER" if k == "ENCOUNTER_NO" else k): v for k, v in GOOD[0].items()}]
    src = SqlViewSource(execute=lambda _: renamed)
    with pytest.raises(AdapterError) as e:
        src.fetch_orders("B1")
    assert e.value.code is ErrorCode.MISSING_COLUMN
    assert "ENCOUNTER_NO" in str(e.value) and "实际列名" in str(e.value)


def test_bad_encoding_and_permission():
    with pytest.raises(AdapterError) as e1:
        SqlViewSource(execute=lambda _: GOOD, encoding="ascii").fetch_orders("B1")
    assert e1.value.code is ErrorCode.BAD_ENCODING
    with pytest.raises(AdapterError) as e2:
        SqlViewSource(execute=lambda _: GOOD, permission=False).fetch_orders("B1")
    assert e2.value.code is ErrorCode.PERMISSION_DENIED


def test_zero_rows_explicit_not_empty_list():
    src = SqlViewSource(execute=lambda _: [])
    with pytest.raises(AdapterError) as e:
        src.fetch_orders("B1")
    assert e.value.code is ErrorCode.EMPTY_BATCH
