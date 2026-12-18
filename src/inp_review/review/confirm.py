"""确认状态机：待确认 → 已确认 → 已回写（持回执号）/ 已驳回 / 待裁定。

本产品唯一改变真实业务状态的一段由药师推进：模型不得推进、不得写回。
非法状态跳转被拒并记错误码。这条状态机是「模型输出永远只是建议」这句承诺的落地位置。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Literal


class ItemState(str, Enum):
    PENDING = "待确认"
    CONFIRMED = "已确认"
    WRITTEN_BACK = "已回写"
    REJECTED = "已驳回"
    DEFERRED = "待裁定"


# 合法跳转表：只有药师（actor=pharmacist）能调用 transition；模型路径调用即失败
ALLOWED: dict[ItemState, set[ItemState]] = {
    ItemState.PENDING: {ItemState.CONFIRMED, ItemState.REJECTED, ItemState.DEFERRED},
    ItemState.CONFIRMED: {ItemState.WRITTEN_BACK},  # 回写成功后由药师确认回执时推进
    ItemState.DEFERRED: {ItemState.CONFIRMED, ItemState.REJECTED},
    ItemState.REJECTED: set(),
    ItemState.WRITTEN_BACK: set(),
}

ACTOR_PHARMACIST = "pharmacist"


class ConfirmError(Exception):
    """非法状态跳转（带错误码）。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class TransitionEvent:
    order_no: str
    rule_id: str
    from_state: str
    to_state: str
    actor: str
    reason: str = ""
    receipt_no: str = ""


@dataclass
class ConfirmLedger:
    """条目状态账；状态迁移日志可回放。"""

    states: dict[tuple[str, str], ItemState] = field(default_factory=dict)
    events: list[TransitionEvent] = field(default_factory=list)
    receipts: dict[tuple[str, str], str] = field(default_factory=dict)
    reject_reasons: dict[tuple[str, str], str] = field(default_factory=dict)

    def register(self, order_no: str, rule_id: str, state: ItemState = ItemState.PENDING) -> None:
        self.states.setdefault((order_no, rule_id), state)

    def state_of(self, order_no: str, rule_id: str) -> ItemState:
        return self.states.get((order_no, rule_id), ItemState.PENDING)

    def transition(
        self, order_no: str, rule_id: str, to_state: ItemState, *,
        actor: str, reason: str = "", receipt_no: str = "",
    ) -> TransitionEvent:
        """只有药师能推进；非法跳转拒绝并记错误码。"""

        if actor != ACTOR_PHARMACIST:
            raise ConfirmError("E_ACTOR_NOT_PHARMACIST",
                               f"只有药师能推进状态（actor={actor}）；模型输出不得推进、不得写回")
        key = (order_no, rule_id)
        current = self.state_of(order_no, rule_id)
        if to_state not in ALLOWED.get(current, set()):
            raise ConfirmError(
                "E_ILLEGAL_TRANSITION",
                f"非法跳转 {current.value} → {to_state.value}（{order_no}/{rule_id}）",
            )
        if to_state is ItemState.WRITTEN_BACK and not receipt_no:
            raise ConfirmError("E_RECEIPT_REQUIRED", "已回写必须持回执号；缺号不算已回写")
        if to_state is ItemState.REJECTED and not reason:
            raise ConfirmError("E_REASON_REQUIRED", "已驳回必须带理由（进入规则卡归纳输入）")
        self.states[key] = to_state
        if receipt_no:
            self.receipts[key] = receipt_no
        if reason:
            self.reject_reasons[key] = reason
        event = TransitionEvent(order_no, rule_id, current.value, to_state.value, actor, reason, receipt_no)
        self.events.append(event)
        return event

    def writeback_candidates(self) -> list[tuple[str, str]]:
        """写回候选 = 仅已确认条目；未确认 / 冲突 / 驳回条目不得出现在写回请求里。"""

        return [k for k, s in self.states.items() if s is ItemState.CONFIRMED]

    def replay(self) -> list[TransitionEvent]:
        return list(self.events)

    def as_dict(self) -> dict[str, object]:
        return {
            "states": {f"{o}|{r}": s.value for (o, r), s in self.states.items()},
            "receipts": {f"{o}|{r}": n for (o, r), n in self.receipts.items()},
            "events": [e.__dict__ for e in self.events],
        }
