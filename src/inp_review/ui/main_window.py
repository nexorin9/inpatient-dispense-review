"""主屏业务封装：把判定条目灌进骨架 + 四类行为态 + 200 行分页。

一屏一个主角：待确认列表占主位，已确认栏为次位，顶部三个大数字为状态锚点。
抽屉是本产品自己的那一下 —— 点一条结论即取回原始医嘱行与依据条款。
界面层不接判定逻辑：条目由外部以 PendingItem 灌进来。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ..models import Verdict, VerdictKind
from .skeleton import MainScreen
from .states import UIState
from .table_model import SEVERITY_ADJUDICATE, SEVERITY_BLOCK, SEVERITY_HINT, ConfirmedItem, PendingItem

PAGE_SIZE = 200


@dataclass
class BehaviorState:
    """四类行为态：加载 / 空 / 错 / 降级。"""

    state: UIState
    message: str = ""
    next_action: str = ""


def verdict_to_pending(v: Verdict) -> PendingItem:
    row = v.row
    severity = SEVERITY_BLOCK if v.kind is VerdictKind.HIT else (
        SEVERITY_ADJUDICATE if v.kind is VerdictKind.UNDECIDABLE else SEVERITY_HINT
    )
    return PendingItem(
        order_no=row.order_no,
        drug_text=f"{row.drug_name} {row.spec}".strip(),
        dose_route=f"{row.dose}{row.dose_unit} / {row.route}".strip(" /"),
        rule_text=f"{v.rule_id} {v.basis.clause}",
        basis_quote=v.basis.quote,
        severity=severity,
        raw_row=row.raw_row,
        basis_clause=v.basis.citation,
        row_no=row.source_row_no,
    )


def paginate(items: list, page: int, page_size: int = PAGE_SIZE) -> list:
    """200 行分页；页码从 1 起，越界返回空（不塌）。"""

    if page < 1 or page_size < 1:
        return []
    start = (page - 1) * page_size
    return items[start:start + page_size]


class ReviewMainWindow(MainScreen):
    """骨架 + 业务灌数据 + 行为态。业务逻辑由外部控制器注入，不在此判定。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._all_pending: list[PendingItem] = []
        self._page = 1
        self._retrieve_fn: Callable[[int, str, str], str] | None = None

    def set_retrieve_fn(self, fn: Callable[[int, str, str], str]) -> None:
        """注入原文库取回函数（行号, 住院号, 医嘱号 → 原文）。"""

        self._retrieve_fn = fn

    def load_verdicts(self, verdicts: list[Verdict]) -> None:
        self._all_pending = [verdict_to_pending(v) for v in verdicts]
        self._page = 1
        self._render_page()

    def set_page(self, page: int) -> None:
        self._page = page
        self._render_page()

    def _render_page(self) -> None:
        self.set_pending_items(paginate(self._all_pending, self._page))
        self.set_metrics(written_back=0)

    def set_behavior_state(self, behavior: BehaviorState) -> None:
        """加载/空/错/降级四态；错态必须给下一步动作，空态不冒充「今天没医嘱」。"""

        self.set_state(behavior.state)
        if behavior.message:
            self.set_status(behavior.message + (f" · {behavior.next_action}" if behavior.next_action else ""))

    def open_drawer_for_current(self) -> str:
        """键盘回车/点击展开抽屉：按需取回原文，取回失败给显式提示。"""

        selection = self.table.currentIndex()
        if not selection.isValid():
            return "未选中条目"
        item = self.model.item_at(selection.row())
        if item is None:
            return "未选中条目"
        if self._retrieve_fn is None:
            return item.raw_row
        text = self._retrieve_fn(item.row_no, "", item.order_no)
        return text or "原文已过期，需重新取数"
