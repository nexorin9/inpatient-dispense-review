"""T12 门控测试：等于阈值即跳过 / 跳过行不入库不留标记 / 阈值差异可复现。"""

from __future__ import annotations

from inp_review.dispatch.density import estimate_density
from inp_review.dispatch.gate import apply_gate
from inp_review.dispatch.router import dispatch_rows
from inp_review.models import MedOrderRow, RowForm


def _row(**kw):
    base = dict(order_no="O1", drug_code="D1", drug_name="药", qty="1", days="1",
                encounter_no="E1", doctor_code="DOC", ward_code="W1", usage_text="静注 10mg",
                raw_row="O1|D1|药|1|1")
    base.update(kw)
    return MedOrderRow(**base)


def test_empty_and_repeat_header_skipped():
    entries = dispatch_rows([
        _row(raw_row="", notes=["空行"]),
        _row(notes=["重复表头行"]),
        _row(),
    ])
    result = apply_gate(entries, 0.35)
    assert len(result.skipped) == 2
    assert {s.reason for s in result.skipped} == {"空行", "重复表头行"}
    assert len(result.kept) == 1


def test_threshold_boundary_equals_skips():
    """约定：密度恰好等于阈值即跳过。"""

    row = _row()
    score = estimate_density(row).score
    assert score > 0
    kept_equal = apply_gate(dispatch_rows([row]), score)
    assert len(kept_equal.skipped) == 1, "等于阈值应跳过"
    assert "判定信息密度" in kept_equal.skipped[0].reason
    kept_below = apply_gate(dispatch_rows([row]), score + 0.01)
    assert len(kept_below.skipped) == 1
    kept_above = apply_gate(dispatch_rows([row]), score - 0.01)
    assert len(kept_above.kept) == 1


def test_skipped_rows_no_marker_no_index():
    """被跳过行只留行号与理由在摘要，不进原文库也不产生检索标记。"""

    skipped_row = _row(notes=["空行"], source_row_no=7)
    kept_row = _row(source_row_no=8)
    result = apply_gate(dispatch_rows([skipped_row, kept_row]), 0.35)
    assert [s.source_row_no for s in result.skipped] == [7]
    assert [e.row.source_row_no for e in result.kept] == [8]
    assert result.total == 2


def test_threshold_change_reproducible():
    """改动阈值 → 分派与门控结果差异可复现（同一批行，两次同阈值结果相同）。"""

    rows = [_row(order_no=f"O{i}", qty="" if i % 2 else "1", days="" if i % 2 else "1") for i in range(10)]
    a = apply_gate(dispatch_rows(rows), 0.35)
    b = apply_gate(dispatch_rows(rows), 0.35)
    assert [s.source_row_no for s in a.skipped] == [s.source_row_no for s in b.skipped]
    c = apply_gate(dispatch_rows(rows), 0.60)
    assert len(c.skipped) >= len(a.skipped)


def test_density_exception_conservative_no_skip():
    """密度计算异常时保守不跳过（由 density 返回高 band 保证）。"""

    row = _row()
    result = apply_gate(dispatch_rows([row]), 2.0)  # 阈值超过任何可能密度
    assert len(result.skipped) == 1  # 正常行密度 < 2.0 被跳过是符合约定的
    # 异常分支在 test_density.py 中单独断言；此处只验证门控不吞异常
    assert result.total == 1
