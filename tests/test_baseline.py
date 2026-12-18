"""T18 不压缩基线 runner 测试：全量上下文 / 条目与压缩路径同构 / 无凭据只跑规则层。"""

from __future__ import annotations

import json
from pathlib import Path

from inp_review.models import MedOrderRow
from inp_review.review.baseline import BaselineItem, items_from_rows, run_baseline

SAMPLES = Path(__file__).parent / "samples"
ORDERS = SAMPLES / "当批提药单样例.xlsx"
CATALOG = SAMPLES / "院内药品目录.xlsx"


def test_baseline_items_have_order_rule_basis():
    items, n = run_baseline(ORDERS, CATALOG, Path("/tmp/np-baseline-items.json"))
    assert n >= 10
    assert items
    for item in items:
        assert item.order_no and item.rule_id and item.basis_clause
    payload = json.loads(Path("/tmp/np-baseline-items.json").read_text(encoding="utf-8"))
    assert payload and all({"order_no", "rule_id", "basis_clause"} <= set(p) for p in payload)


def test_baseline_is_isomorphic_with_compressed():
    """基线条目与压缩路径条目同构（同字段 / 同配对键 order_no+rule_id）。"""

    from inp_review.review.parity import run_parity

    report = run_parity(ORDERS, CATALOG)
    assert all(isinstance(i, BaselineItem) for i in report.missed + report.extra)
    assert report.baseline_count == report.compressed_count == report.common
    assert report.agreement >= 0.95


def test_baseline_skips_non_medication_rows():
    """空行 / 重复表头 / 备注散文不是医嘱，两边都不该判。"""

    rows = [
        MedOrderRow(notes=["空行"], source_row_no=1),
        MedOrderRow(order_no="医嘱号", drug_code="药品编码", notes=["重复表头行"], source_row_no=2),
        MedOrderRow(remark="病区已核对", source_row_no=3),  # 备注散文，无医嘱号
        MedOrderRow(order_no="O1", drug_code="D1", days="3", qty="3", source_row_no=4),
    ]
    items = items_from_rows(rows, {})
    assert all(i.order_no == "O1" for i in items)


def test_no_llm_credentials_still_produces_items():
    """无模型凭据时只跑规则层，条目集合仍可产出。"""

    items, n = run_baseline(ORDERS, CATALOG, Path("/tmp/np-baseline-nollm.json"))
    assert n > 0 and items
    assert all(i.layer == "规则层" for i in items)
