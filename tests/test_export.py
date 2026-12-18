"""T37 导出清单测试：xlsx 可读回 / 行数一致 / 隐私检查拒绝导出。"""

from __future__ import annotations

import pytest
from openpyxl import load_workbook

from inp_review.models import Basis, Layer, MedOrderRow, Verdict, VerdictKind
from inp_review.report.export import (
    EXPORT_COLUMNS, PrivacyCheckError, check_privacy, export_xlsx,
)


def _verdicts(n=3):
    out = []
    for i in range(n):
        out.append(Verdict(
            rule_id="R1", rule_name="测试", kind=VerdictKind.HIT, layer=Layer.RULE,
            basis=Basis("《处方管理办法》", "卫生部令第53号", "第二十五条", "逐日开具"),
            row=MedOrderRow(encounter_no=f"<E-{i}>", order_no=f"<O-{i}>", drug_name="药",
                            spec="1ml", dose="1", dose_unit="mg", route="静注",
                            source_row_no=i + 3, raw_row=f"<O-{i}>|药"),
            reason="测试",
        ))
    return out


def test_export_roundtrip_row_count(tmp_path):
    path = tmp_path / "清单.xlsx"
    returned = export_xlsx(_verdicts(3), path, catalog_version="v1", exported_at="2026-11-21 08:00")
    assert returned == path
    wb = load_workbook(path, read_only=True, data_only=True)
    rows = list(wb.active.iter_rows(values_only=True))
    wb.close()
    # 2 行标题 + 表头 + 3 条
    assert len(rows) == 5
    assert list(rows[1]) == EXPORT_COLUMNS
    assert "2026-11-21 08:00" in str(rows[0]) and "v1" in str(rows[0])


def test_privacy_check_rejects_id_card():
    rows = [[1, "<E-1>", "<O-1>", "药", "剂量", "R1", "第二十五条", "短引", 3, "规则层", "", "待确认", ""]]
    rows[0][3] = "110101199001011234"
    with pytest.raises(PrivacyCheckError, match="身份证"):
        check_privacy(rows)
    rows[0][3] = "药"
    check_privacy(rows)  # 通过


def test_privacy_check_rejects_diagnosis():
    rows = [["临床诊断全文", "高血压玉米"]]
    with pytest.raises(PrivacyCheckError):
        check_privacy(rows)


def test_state_and_receipt_in_export(tmp_path):
    path = tmp_path / "清单.xlsx"
    export_xlsx(_verdicts(1), path,
                state_of=lambda k: "已回写", receipt_of=lambda k: "RECEIPT-9",
                exported_at="T")
    wb = load_workbook(path, read_only=True, data_only=True)
    data_row = list(wb.active.iter_rows(values_only=True))[2]  # 标题 / 表头 / 第 1 条数据
    wb.close()
    assert "已回写" in data_row and "RECEIPT-9" in data_row
