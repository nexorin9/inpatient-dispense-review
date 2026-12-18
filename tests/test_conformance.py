"""T29 取数一致性校验：T1/T2/T3 同份样例逐字段相等 + T4 独立路径。"""

from __future__ import annotations

from openpyxl import Workbook

from inp_review.adapters.conformance import (
    check_conformance, check_manual_roster_conformance, diff_rows, sample_canonical_rows,
)
from inp_review.adapters.manual_roster import ManualRoster
from inp_review.models import MedOrderRow


def test_three_paths_field_equal():
    result = check_conformance(xlsx_path="/tmp/np-conformance-test.xlsx")
    assert result["passed"], result["differences"]
    assert result["differences"]["T2_file"] == []
    assert result["differences"]["T3_api"] == []


def test_diff_rows_detects_field():
    a = MedOrderRow(order_no="O1", qty="1")
    b = MedOrderRow(order_no="O1", qty="2")
    assert "qty" in diff_rows(a, b)
    assert diff_rows(a, a) == []


def test_t4_independent_path(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.append(["医师编码", "处方权范围", "台账版本"])
    ws.append(["<DOC-01>", "麻醉药品处方权", "v1"])
    path = tmp_path / "roster.xlsx"
    wb.save(path)
    found = check_manual_roster_conformance(path, doctor_code="<DOC-01>")
    missing = check_manual_roster_conformance(path, doctor_code="<DOC-99>")
    assert found["found"] and found["version"] == "v1"
    assert not missing["found"] and "不可判定" in missing["scope"]


def test_sample_has_no_real_identifiers():
    sample = sample_canonical_rows()[0]
    assert all(str(v).startswith("<") or isinstance(v, str) for v in sample.values())
    assert all(key.startswith("<") for key in ("encounter_no", "order_no", "drug_code")
               for key in [sample[key]])
