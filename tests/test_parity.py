"""T19 对拍闸门测试：一致率 ≥0.95 / 低于阈值非零退出 / 漏判清单逐条 + 原因分类。"""

from __future__ import annotations

from pathlib import Path

import pytest

from inp_review.review.baseline import BaselineItem
from inp_review.review.parity import (
    DEFAULT_THRESHOLD, compare_sets, render_markdown, run_parity,
)

SAMPLES = Path(__file__).parent / "samples"
ORDERS = SAMPLES / "当批提药单样例.xlsx"
CATALOG = SAMPLES / "院内药品目录.xlsx"


def _item(order, rule, clause="第二十五条"):
    return BaselineItem(order_no=order, rule_id=rule, basis_clause=clause,
                        kind="命中", layer="规则层")


def test_agreement_threshold_and_missed_list():
    baseline = [_item("<ORDER-0001>", "R1"), _item("<ORDER-0002>", "R1"),
                _item("<ORDER-0003>", "R9")]
    compressed = [_item("<ORDER-0001>", "R1"), _item("<ORDER-0002>", "R1")]
    report = compare_sets(baseline, compressed, skipped_rows={3})
    assert report.agreement == pytest.approx(2 / 3)
    assert not report.passed
    assert [i.order_no for i in report.missed] == ["<ORDER-0003>"]
    assert report.reasons["门控误跳"]

    # 压缩有基线无 → 多报
    extra_report = compare_sets([_item("A", "R1")], [_item("A", "R1"), _item("B", "R2")])
    assert [i.order_no for i in extra_report.extra] == ["B"]


def test_real_slice_agreement_at_least_095():
    report = run_parity(ORDERS, CATALOG)
    assert report.agreement >= DEFAULT_THRESHOLD
    assert report.passed
    assert report.missed == []


def test_low_threshold_nonzero_exit_semantics(tmp_path):
    """把阈值调到不可能达到的值 → passed=False（CLI 据此非零退出）；漏判清单落盘。"""

    report = run_parity(ORDERS, CATALOG, threshold=1.10)
    assert not report.passed
    out = tmp_path / "parity.json"
    from inp_review.review.parity import run_parity as rp
    rp(ORDERS, CATALOG, threshold=1.10, out_report=out)
    payload = out.read_text(encoding="utf-8")
    assert "passed" in payload and "missed" in payload


def test_report_has_missed_section_and_reason_categories():
    report = run_parity(ORDERS, CATALOG)
    text = render_markdown(report)
    for token in ("条目集合一致率", "漏判清单", "多报清单", "门控误跳", "密度误判", "语义层差异"):
        assert token in text, token
