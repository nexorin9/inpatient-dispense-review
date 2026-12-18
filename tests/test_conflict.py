"""T22 冲突层测试：两层不一致两栏可见 / 冲突不进写回 / 冲突分类。"""

from __future__ import annotations

from inp_review.models import Basis, Layer, MedOrderRow, Verdict, VerdictKind
from inp_review.semantic.conflict import find_conflicts, is_writeback_eligible
from inp_review.semantic.judge import SemanticItem


def _verdict(kind, order="O1", rule="R5"):
    return Verdict(rule_id=rule, rule_name="测试", kind=kind, layer=Layer.RULE,
                   basis=Basis("d", "n", "c", "q"), row=MedOrderRow(order_no=order), reason="")


def _item(verdict, order="O1", rule="R5"):
    return SemanticItem(order_no=order, rule_id=rule, basis_clause="c", basis_quote="q",
                        verdict=verdict, confidence=0.9, reason="")


def test_rule_hit_semantic_clear_is_conflict():
    conflicts = find_conflicts([_verdict(VerdictKind.HIT)], [_item("放行")])
    assert len(conflicts) == 1
    c = conflicts[0]
    assert c.rule_side == "拦截" and c.semantic_side == "放行"
    assert "口径差" in c.reason
    assert conflicts[0].layer == "冲突层"


def test_rule_clear_semantic_hit_is_conflict():
    conflicts = find_conflicts([_verdict(VerdictKind.CLEAR)], [_item("拦截")])
    assert len(conflicts) == 1 and "证据不足" in conflicts[0].reason


def test_agreeing_layers_no_conflict():
    assert find_conflicts([_verdict(VerdictKind.HIT)], [_item("拦截")]) == []
    assert find_conflicts([_verdict(VerdictKind.CLEAR)], [_item("放行")]) == []


def test_conflict_not_writeback_eligible():
    conflicts = find_conflicts([_verdict(VerdictKind.HIT)], [_item("放行")])
    assert is_writeback_eligible("O1", "R5", conflicts) is False
    assert is_writeback_eligible("O2", "R5", conflicts) is True


def test_two_columns_visible_in_dict():
    conflicts = find_conflicts([_verdict(VerdictKind.HIT)], [_item("放行")])
    d = conflicts[0].as_dict()
    assert d["rule_side"] and d["semantic_side"] and d["rule_side"] != d["semantic_side"]
