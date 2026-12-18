"""冲突层：规则层与语义层结论不一致时并列展示并转「待药师裁定」，不自动取一方。

两层判定冲突是常态（口径不同、语义更宽松或更严）。产品不替药师做决定：
两栏并列 + 标出冲突原因 + 统一进「待药师裁定」。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..models import Layer, Verdict, VerdictKind
from .judge import SemanticItem


@dataclass(frozen=True)
class ConflictItem:
    order_no: str
    rule_id: str
    rule_side: str
    semantic_side: str
    reason: str
    layer: str = "冲突层"

    def as_dict(self):
        return dict(order_no=self.order_no, rule_id=self.rule_id, rule_side=self.rule_side,
                    semantic_side=self.semantic_side, reason=self.reason, layer=self.layer)


def _side_of(kind: VerdictKind) -> str:
    return {VerdictKind.HIT: "拦截", VerdictKind.CLEAR: "放行", VerdictKind.UNDECIDABLE: "不可判定"}[kind]


def find_conflicts(rule_verdicts: list[Verdict], semantic_items: list[SemanticItem]) -> list[ConflictItem]:
    """按 (order_no, rule_id) 比对两层结论；不一致 → 冲突条目（两栏均可见）。"""

    rule_map = {(v.order_no, v.rule_id): v for v in rule_verdicts}
    conflicts: list[ConflictItem] = []
    for item in semantic_items:
        key = (item.order_no, item.rule_id)
        rv = rule_map.get(key)
        if rv is None:
            continue
        r_side = _side_of(rv.kind)
        s_side = item.verdict
        if r_side == s_side:
            continue
        if r_side == "拦截" and s_side == "放行":
            reason = "口径差：规则层按硬规则拦截，语义层结合上下文放行"
        elif r_side == "放行" and s_side == "拦截":
            reason = "证据不足：规则层目录判放行，语义层发现跨行风险"
        elif "不可判定" in (r_side, s_side):
            reason = "证据不足：一层不可判定"
        else:
            reason = "分级口径未确认：两层处置不同"
        conflicts.append(ConflictItem(item.order_no, item.rule_id, r_side, s_side, reason))
    return conflicts


def is_writeback_eligible(order_no: str, rule_id: str, conflicts: list[ConflictItem]) -> bool:
    """冲突条目不进写回请求（被测断言）。"""

    return not any(c.order_no == order_no and c.rule_id == rule_id for c in conflicts)
