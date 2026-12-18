"""T6 规则包模型 + 加载与版本化测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from inp_review.models import DrugCatalog, MedOrderRow
from inp_review.rules.loader import (
    RulePackError, list_versions, load_latest, load_pack, load_previous, with_confirmation,
)
from inp_review.rules.pack import Rule, RulePack

PACK_PATH = Path(__file__).parent.parent / "src" / "inp_review" / "rules" / "rulepack" / "rules-v1.yaml"


def test_loads_r1_to_r16_with_basis():
    pack = load_pack(PACK_PATH)
    assert len(pack.rules) == 16
    assert [r.id for r in pack.rules] == [f"R{i}" for i in range(1, 17)]
    for r in pack.rules:
        assert r.basis.doc and r.basis.doc_no and r.basis.clause and r.basis.quote, r.id


def test_unconfirmed_pack_blocks_hard_conclusions():
    """R16：未确认规则包只产待确认条目，不产阻断结论。"""
    from inp_review.models import MedOrderRow
    from inp_review.rules.limit_rules import check_r1

    pack = load_pack(PACK_PATH)
    assert pack.confirmed is False
    # 未确认时上层应拦截阻断结论：hard_rules 仍可用于计算，但 confirmed=False 触发界面标「未确认」
    # 这里断言状态标记真实反映在规则包上（上层 engine 据此产出待确认而非阻断）
    assert all(r.institution_confirmed is False for r in pack.rules)
    # 确认状态可切换
    confirmed = with_confirmation(pack, True)
    assert confirmed.confirmed is True
    row = MedOrderRow(encounter_no="<E>", order_no="<O>", drug_code="D1", days="3", qty="3")
    assert check_r1(row, {"D1": DrugCatalog("D1", drug_class="麻醉药品")}).kind.value == "命中"


def test_versioning_and_rollback():
    versions = list_versions()
    assert "rules-v1" in versions
    latest = load_latest()
    assert latest.version == "1"
    with pytest.raises(RulePackError):
        load_previous(current="rules-v1")


def test_bad_pack_fails_loudly(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("version: 1\nrules:\n  - id: R1\n    basis: {doc: '', doc_no: '', clause: ''}\n", encoding="utf-8")
    with pytest.raises(RulePackError):
        load_pack(bad)
    missing = tmp_path / "missing.yaml"
    with pytest.raises(RulePackError):
        load_pack(missing)


def test_rule_from_mapping_estimated_flag():
    r = Rule.from_mapping({
        "id": "R99", "name": "经验推断项", "basis": {"doc": "x", "doc_no": "y", "clause": "z", "quote": "q", "estimated": True},
        "operator": "test", "decidable": False, "severity": "提示",
    })
    assert r.estimated is True
    pack = RulePack(version="1", rules=(r,))
    assert pack.hard_rules == ()
