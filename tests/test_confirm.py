"""T30 确认状态机测试：合法/非法跳转 / 只有药师能推进 / 模型调用失败 / 日志可回放。"""

from __future__ import annotations

import pytest

from inp_review.review.confirm import (
    ACTOR_PHARMACIST, ConfirmError, ConfirmLedger, ItemState,
)


def _ledger():
    l = ConfirmLedger()
    l.register("O1", "R1")
    return l


def test_legal_path():
    l = _ledger()
    l.transition("O1", "R1", ItemState.CONFIRMED, actor=ACTOR_PHARMACIST)
    l.transition("O1", "R1", ItemState.WRITTEN_BACK, actor=ACTOR_PHARMACIST, receipt_no="<RECEIPT-001>")
    assert l.state_of("O1", "R1") is ItemState.WRITTEN_BACK
    assert l.receipts[("O1", "R1")] == "<RECEIPT-001>"


def test_illegal_transitions_rejected_with_code():
    l = _ledger()
    with pytest.raises(ConfirmError) as e1:
        l.transition("O1", "R1", ItemState.WRITTEN_BACK, actor=ACTOR_PHARMACIST, receipt_no="R")
    assert e1.value.code == "E_ILLEGAL_TRANSITION"
    l.transition("O1", "R1", ItemState.CONFIRMED, actor=ACTOR_PHARMACIST)
    l.transition("O1", "R1", ItemState.WRITTEN_BACK, actor=ACTOR_PHARMACIST, receipt_no="R")
    with pytest.raises(ConfirmError) as e2:
        l.transition("O1", "R1", ItemState.REJECTED, actor=ACTOR_PHARMACIST, reason="改主意")
    assert e2.value.code == "E_ILLEGAL_TRANSITION"


def test_only_pharmacist_can_advance():
    l = _ledger()
    for actor in ("model", "semantic_layer", "system", "auto"):
        with pytest.raises(ConfirmError) as e:
            l.transition("O1", "R1", ItemState.CONFIRMED, actor=actor)
        assert e.value.code == "E_ACTOR_NOT_PHARMACIST"
    assert l.state_of("O1", "R1") is ItemState.PENDING


def test_receipt_and_reason_required():
    l = _ledger()
    l.transition("O1", "R1", ItemState.CONFIRMED, actor=ACTOR_PHARMACIST)
    with pytest.raises(ConfirmError) as e1:
        l.transition("O1", "R1", ItemState.WRITTEN_BACK, actor=ACTOR_PHARMACIST)
    assert e1.value.code == "E_RECEIPT_REQUIRED"
    # 理由必填从待确认 → 已驳回路径验证（该路径合法，缺理由应被拒）
    l2 = _ledger()
    with pytest.raises(ConfirmError) as e2:
        l2.transition("O1", "R1", ItemState.REJECTED, actor=ACTOR_PHARMACIST)
    assert e2.value.code == "E_REASON_REQUIRED"


def test_deferred_then_confirm_and_writeback_candidates():
    l = _ledger()
    l.transition("O1", "R1", ItemState.DEFERRED, actor=ACTOR_PHARMACIST)
    assert l.writeback_candidates() == []
    l.transition("O1", "R1", ItemState.CONFIRMED, actor=ACTOR_PHARMACIST)
    assert l.writeback_candidates() == [("O1", "R1")]


def test_transition_log_replayable():
    l = _ledger()
    l.transition("O1", "R1", ItemState.CONFIRMED, actor=ACTOR_PHARMACIST)
    l.transition("O1", "R1", ItemState.WRITTEN_BACK, actor=ACTOR_PHARMACIST, receipt_no="R1")
    events = l.replay()
    assert [(e.from_state, e.to_state) for e in events] == [("待确认", "已确认"), ("已确认", "已回写")]
    assert "已回写" in l.as_dict()["states"]["O1|R1"]
