"""T24 适配层底座测试：MedOrderSource 协议 / 统一结构 / 实体绑定 / 可区分错误码。"""

from __future__ import annotations

from inp_review.adapters.base import AdapterError, ErrorCode, MedOrderSource
from inp_review.adapters.his_api import HisApiSource
from inp_review.adapters.sql_view import SqlViewSource
from inp_review.models import DrugCatalog, MedOrderRow, PrescriberAuthority


def test_protocol_runtime_checkable():
    assert isinstance(SqlViewSource(execute=lambda _: []), MedOrderSource)
    assert isinstance(HisApiSource(), MedOrderSource)


def test_entity_key_three_fields():
    row = MedOrderRow(encounter_no="E", order_no="O", drug_code="D", drug_name="通用名")
    assert row.entity_key == ("E", "O", "D")
    assert row.entity_key != ("E", "O", "通用名")


def test_error_codes_distinguishable():
    codes = {e.value for e in ErrorCode}
    for expected in ("E_MISSING_COLUMN", "E_ENCODING", "E_PERMISSION", "E_CONNECT",
                     "E_ENTITY_BINDING", "E_IDEMPOTENCY"):
        assert expected in codes
    err = AdapterError(ErrorCode.MISSING_COLUMN, "缺列", detail="实际列名 vs 期望列名")
    assert err.code is ErrorCode.MISSING_COLUMN and "缺列" in str(err)


def test_missing_column_encoding_permission_three_inputs(tmp_path):
    # 缺列
    src = SqlViewSource(execute=lambda _: [{"ENCOUNTER_NO": "E", "ORDER_NO": "O"}])
    try:
        src.fetch_orders("B")
    except AdapterError as exc:
        assert exc.code is ErrorCode.MISSING_COLUMN and "DRUG_CODE" in str(exc)
    else:
        raise AssertionError("缺列应报错")
    # 编码
    bad_enc = SqlViewSource(execute=lambda _: [], encoding="latin1")
    try:
        bad_enc.fetch_orders("B")
    except AdapterError as exc:
        assert exc.code is ErrorCode.BAD_ENCODING
    else:
        raise AssertionError("非 UTF-8 编码应报错")
    # 权限
    no_perm = SqlViewSource(execute=lambda _: [], permission=False)
    try:
        no_perm.fetch_orders("B")
    except AdapterError as exc:
        assert exc.code is ErrorCode.PERMISSION_DENIED
    else:
        raise AssertionError("无权限应报错")
