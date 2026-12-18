"""T4 金标准夹具自检测试：来源如实、门槛达标、住院/种子分区、非生成器产出。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

GOLD = Path(__file__).parent / "gold"
CASES = GOLD / "cases.json"


@pytest.fixture(scope="module")
def payload():
    return json.loads(CASES.read_text(encoding="utf-8"))


def test_fixture_threshold(payload):
    meta = payload["_meta"]
    assert meta["总数"] >= 60
    assert meta["住院手写例"] >= 40
    assert meta["负样本占比"] >= 0.50


def test_fields_complete(payload):
    required = ("case_id", "input", "expected_verdict", "expected_basis",
                "expected_layer", "is_negative", "source", "annotators")
    for c in payload["cases"]:
        for k in required:
            assert k in c and c[k] not in (None, "", []), (c.get("case_id"), k)
        assert c["expected_verdict"] in {"拦截", "不拦截", "不可判定", "待裁定"}


def test_seed_cases_are_anchors(payload):
    seeds = [c for c in payload["cases"] if c["scoring_scope"] == "anchor"]
    assert len(seeds) == 10
    assert all("种子" in c["source"] for c in seeds)
    assert {c["case_id"] for c in seeds} == {f"rx-{i:03d}" for i in range(1, 11)}


def test_source_is_honest(payload):
    """环境无法安排执业药师到场：不得谎称药师标注。"""
    hand = [c for c in payload["cases"] if c["scoring_scope"] == "inpatient"]
    assert hand
    for c in hand:
        assert "人工手写标注" in c["source"]
        assert "待院内药师复核" in c["source"]
        assert not any("执业药师独立标注" in a for a in c["annotators"])


def test_negative_samples_cover_four_categories(payload):
    """负样本覆盖：应判不出 / 应拒判 / 待裁定（应拒绝临床判断）/ 边界。"""
    neg = [c for c in payload["cases"] if c["is_negative"]]
    kinds = {c["expected_verdict"] for c in neg}
    assert "不拦截" in kinds
    assert "不可判定" in kinds
    assert "待裁定" in kinds
    assert len(neg) >= 30


def test_check_script_passes():
    import subprocess
    import sys

    result = subprocess.run([sys.executable, str(GOLD / "check.py")], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "达标           是" in result.stdout
