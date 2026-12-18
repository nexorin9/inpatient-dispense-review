"""T9 规则层回归闸门：三数达门槛 + 误判清单 + 报告非恒真（改错期望后回归失败）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from inp_review.rules.regression import run_gold

ROOT = Path(__file__).parent.parent
CASES = ROOT / "tests" / "gold" / "cases.json"
REPORT = ROOT / "reports" / "gold-matrix.md"


def test_thresholds():
    m = run_gold()
    assert m.precision >= 0.92, m.as_dict()
    assert m.recall >= 0.85, m.as_dict()
    assert m.refusal_rate >= 0.10, m.as_dict()
    assert m.passed


def test_report_has_three_numbers_and_misjudged_section():
    text = REPORT.read_text(encoding="utf-8")
    for token in ("precision", "recall", "拒判率", "逐条误判清单", "tests/gold/cases.json"):
        assert token in text, token
    assert "tests/stress" in text and "不参与" in text


def test_report_not_truthy_by_mutation(tmp_path):
    """故意把一条拦截期望改成不拦截 → 回归失败（证明报告不是恒真）。"""

    payload = json.loads(CASES.read_text(encoding="utf-8"))
    positives = [c for c in payload["cases"]
                 if c.get("scoring_scope") == "inpatient" and c["expected_verdict"] == "拦截"]
    # 改两条拦截期望为不拦截：precision 从 1.0 降到 21/23≈0.913，跌破 0.92 门槛
    for target in positives[:2]:
        target["expected_verdict"] = "不拦截"
    mutated = tmp_path / "cases-mutated.json"
    mutated.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    m = run_gold(mutated)
    assert m.precision < 0.92, "改错期望后 precision 应跌破门槛，证明回归非恒真"


def test_stress_data_not_in_gold():
    gold = json.loads(CASES.read_text(encoding="utf-8"))
    assert all(c.get("scoring_scope") in ("inpatient", "anchor") for c in gold["cases"])
    assert gold["_meta"]["负样本占比"] >= 0.50
