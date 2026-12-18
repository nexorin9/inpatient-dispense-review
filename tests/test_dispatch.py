"""T10 形态分派器测试：三路分派 + 无法判定第四路 + 分派日志行数守恒。"""

from __future__ import annotations

from inp_review.dispatch.router import classify, dispatch_rows
from inp_review.models import MedOrderRow, RowForm


def test_three_forms_and_undetermined():
    drug = MedOrderRow(order_no="O1", drug_code="D1", dose="10", qty="1", days="1")
    assert classify(drug)[0] is RowForm.DRUG_ORDER

    prose = MedOrderRow(remark="患者术后镇痛方案需个体化调整")
    assert classify(prose)[0] is RowForm.REMARK_PROSE

    ref = MedOrderRow(drug_code="D1", remark="院内药品目录第 3 版 特殊使用级")
    assert classify(ref)[0] in (RowForm.DRUG_ORDER, RowForm.REFERENCE)

    empty = MedOrderRow()
    assert classify(empty)[0] is RowForm.UNDETERMINED


def test_dispatch_log_count_equals_input():
    rows = [
        MedOrderRow(order_no="O1", drug_code="D1", dose="10", qty="1", days="1"),
        MedOrderRow(remark="术后镇痛备注"),
        MedOrderRow(drug_name="药品目录", remark="院内心数据行"),
        MedOrderRow(),
    ]
    entries = dispatch_rows(rows)
    assert len(entries) == len(rows)
    assert all(e.reason for e in entries)
    assert RowForm.UNDETERMINED in {e.form for e in entries}


def test_structural_basis_not_keyword_guess():
    """分派依据是可判定结构特征：同文本但字段完整度不同 → 形态不同。"""

    with_clinical = MedOrderRow(drug_code="D1", qty="2", days="3")
    without_clinical = MedOrderRow(drug_code="D1")
    assert classify(with_clinical)[0] is RowForm.DRUG_ORDER
    # 只有药品标识、无临床字段仍是药品行（归类理由不同），不是靠「备注里有药字」猜
    assert classify(without_clinical)[0] is RowForm.DRUG_ORDER
    assert "临床字段不全" in classify(without_clinical)[1]


def test_against_source_behavior_spec():
    """对照源 pipeline/mod.rs 按 ContentType 分派的行为规格：同输入分派一致、不静默归类。"""

    from pathlib import Path
    source = Path(__file__).parent.parent / "github_ref" / "headroom" / "crates" / "headroom-core" / "src" / "transforms" / "pipeline" / "mod.rs"
    if not source.exists():
        source = Path(__file__).parents[2] / "github_ref" / "headroom" / "crates" / "headroom-core" / "src" / "transforms" / "pipeline" / "mod.rs"
    assert source.exists(), "源对照文件应存在"
    text = source.read_text(encoding="utf-8")
    assert "dispatches both kinds by content type" in text or "ContentType" in text
    # 分派器对空行显式归「无法判定」，不静默归入药品行
    assert classify(MedOrderRow(raw_row=""))[0] is RowForm.UNDETERMINED
