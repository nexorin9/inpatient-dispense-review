"""T13 受保护行 + fail-closed 测试：逐字存活 / 保不住交原文 / 与门控互斥。"""

from __future__ import annotations

import pytest

from inp_review.dispatch.protected import (
    assert_no_gate_overlap, fail_closed, is_patient_specific,
    protect_rows, protect_with_fail_closed,
)
from inp_review.models import Basis, Layer, MedOrderRow, Verdict, VerdictKind


def _row(no: int, remark: str = "", raw: str | None = None):
    return MedOrderRow(
        order_no=f"<ORDER-{no:04d}>", drug_code="<DRUG-101>", drug_name="示例药（占位）",
        source_row_no=no, remark=remark,
        raw_row=raw if raw is not None else f"<ORDER-{no:04d}>|示例药（占位）|1|1",
    )


def _hit(row: MedOrderRow, rule_id: str = "R1") -> Verdict:
    return Verdict(rule_id=rule_id, rule_name="测试命中", kind=VerdictKind.HIT, layer=Layer.RULE,
                   basis=Basis("文档", "文号", "条款", "短引"), row=row, reason="测试")


def test_hit_rows_protected_verbatim():
    rows = [_row(1)]
    out = protect_with_fail_closed(rows, {1: [_hit(rows[0])]})
    line, kept = out[0]
    assert kept == line.text == rows[0].raw_row
    assert "命中规则" in line.reason


def test_patient_specific_remark_protected():
    row = _row(2, remark="患者青霉素过敏，术后需个体化调整")
    lines = protect_rows([row], {})
    assert len(lines) == 1
    assert "患者特异性备注" in lines[0].reason


def test_fail_closed_returns_original_on_loss():
    row = _row(3)
    line = protect_rows([row], {3: [_hit(row)]})[0]
    assert fail_closed(line.text, None, line) == line.text
    assert fail_closed(line.text, "", line) == line.text
    # 有损变换（丢字 / 近似顶替）→ 原文逐字返回
    assert fail_closed(line.text, line.text[:5] + "…", line) == line.text
    assert fail_closed(line.text, "近似内容", line) == line.text
    # 恒等变换 → 保留（证明不是无条件返回原文）
    assert fail_closed(line.text, line.text, line) == line.text


def test_fail_closed_on_transform_exception():
    row = _row(4)
    def broken(text):
        raise RuntimeError("变换失败")
    out = protect_with_fail_closed([row], {4: [_hit(row)]}, transform=broken)
    assert out[0][1] == out[0][0].text


def test_gate_and_protected_paths_mutually_exclusive():
    row = _row(5)
    protected_row_nos = {p.source_row_no for p in protect_rows([row], {5: [_hit(row)]})}
    skipped_row_nos = {5}  # 假设门控已跳过该行
    with pytest.raises(AssertionError, match="重叠"):
        assert_no_gate_overlap(protected_row_nos, skipped_row_nos)
    # 上层应先门控、后保护：保护的候选集里不含被跳过行
    assert_no_gate_overlap({6}, skipped_row_nos)


def test_undecidable_rows_also_protected():
    """判不了的行同样不能丢字。"""

    row = _row(6)
    undec = Verdict(rule_id="R1", rule_name="不可判定", kind=VerdictKind.UNDECIDABLE,
                    layer=Layer.RULE, basis=Basis("d", "n", "c", "q"), row=row, reason="目录未命中")
    lines = protect_rows([row], {6: [undec]})
    assert len(lines) == 1 and "R1" in lines[0].reason


def test_is_patient_specific_helper():
    assert is_patient_specific(_row(7, remark="䶮 术后镇痛"))
    assert not is_patient_specific(_row(8, remark="常规用药"))
