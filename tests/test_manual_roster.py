"""T4 人工台账适配器测试：查不到即不可判定 / 版本冲突 / 科室别名 / 离职未清理。"""

from __future__ import annotations

from openpyxl import Workbook

from inp_review.adapters.base import AdapterError, ErrorCode
from inp_review.adapters.manual_roster import ManualRoster


def _roster(path, rows, *, version="v1"):
    wb = Workbook()
    ws = wb.active
    ws.append(["医师编码", "处方权范围", "台账版本"])
    for r in rows:
        ws.append(r)
    wb.save(path)
    return ManualRoster(path)


def test_missing_doctor_is_undecidable_not_clear(tmp_path):
    m = _roster(tmp_path / "r.xlsx", [["<DOC-01>", "麻醉药品处方权", "v1"]])
    assert m.lookup_prescriber("<DOC-99>") is None  # 上层据此判不可判定，不默认有权限
    entry = m.lookup_prescriber("<DOC-01>")
    assert entry and "麻醉" in entry.authority_scope


def test_version_conflict_explicit(tmp_path):
    m = _roster(tmp_path / "r.xlsx", [
        ["<DOC-01>", "麻醉药品处方权", "v1"],
        ["<DOC-01>", "普通处方权", "v2"],
    ])
    assert m.health()["conflicts"]
    try:
        m.lookup_prescriber("<DOC-01>")
    except AdapterError as exc:
        assert exc.code is ErrorCode.IDEMPOTENCY_CONFLICT
    else:
        raise AssertionError("版本冲突应显式报错")


def test_left_employee_not_active(tmp_path):
    m = _roster(tmp_path / "r.xlsx", [["<DOC-02>", "离职 普通处方权", "v1"]])
    assert m.lookup_prescriber("<DOC-02>") is None


def test_department_alias(tmp_path):
    assert ManualRoster.normalize_department("心内") == "心血管内科"
    assert ManualRoster.normalize_department("  ICU ") == "重症医学科"


def test_no_implicit_allow_assertion(tmp_path):
    m = _roster(tmp_path / "r.xlsx", [["<DOC-01>", "普通处方权", "v1"]])
    m.assert_no_implicit_allow()


def test_missing_column_loud(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.append(["姓名", "科室"])
    ws.append(["占位", "占位"])
    wb.save(tmp_path / "bad.xlsx")
    try:
        ManualRoster(tmp_path / "bad.xlsx")
    except AdapterError as exc:
        assert exc.code is ErrorCode.MISSING_COLUMN
    else:
        raise AssertionError("缺编码列应报错")
