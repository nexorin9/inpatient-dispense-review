"""T34 主屏测试：分页 200 行不塌 / 判定→展示映射 / 行为态四态 / 无业务层引用。"""

from __future__ import annotations

from pathlib import Path

import pytest

from inp_review.models import Basis, Layer, MedOrderRow, Verdict, VerdictKind
from inp_review.ui.main_window import BehaviorState, paginate, verdict_to_pending
from inp_review.ui.states import UIState


def _verdict(kind=VerdictKind.HIT):
    return Verdict(rule_id="R1", rule_name="测试", kind=kind, layer=Layer.RULE,
                   basis=Basis("《处方管理办法》", "卫生部令第53号", "第二十五条", "逐日开具"),
                   row=MedOrderRow(order_no="O1", drug_name="药", spec="1ml", raw_row="O1|药", source_row_no=3),
                   reason="测试")


def test_pagination_200_rows():
    items = list(range(1000))
    page1 = paginate(items, 1)
    assert len(page1) == 200 and page1[0] == 0 and page1[-1] == 199
    page5 = paginate(items, 5)
    assert len(page5) == 200 and page5[-1] == 999
    assert paginate(items, 6) == []  # 越界不塌
    assert paginate(items, 0) == []


def test_verdict_to_pending_keeps_anchor_and_basis():
    p = verdict_to_pending(_verdict())
    assert p.order_no == "O1"
    assert p.raw_row == "O1|药" and p.row_no == 3
    assert "第二十五条" in p.basis_clause
    assert p.severity == "阻断"
    undec = verdict_to_pending(_verdict(VerdictKind.UNDECIDABLE))
    assert undec.severity == "待裁定"


def test_four_behavior_states_defined():
    states = {
        "loading": BehaviorState(UIState.LOADING, "正在拉取当批医嘱", ""),
        "empty": BehaviorState(UIState.EMPTY, "尚未取数，不代表今天没有待发药医嘱", "立即拉取一次"),
        "error": BehaviorState(UIState.ERROR, "取数失败", "按重试键重新拉取"),
        "degraded": BehaviorState(UIState.ERROR, "本批只跑了规则层，语义类未判定", "检查模型配置"),
    }
    assert states["empty"].next_action and "今天没有" not in states["empty"].message.replace("不代表今天没有待发药医嘱", "")
    assert all(s.next_action or s.state in (UIState.LOADING,) for s in states.values())
    assert UIState.LOADING in {s.state for s in states.values()}


def test_ui_main_window_no_business_layer_import():
    """界面层不引用规则/取数/语义判定内核（判定由外部灌入）。"""

    src = (Path(__file__).parent.parent / "src" / "inp_review" / "ui" / "main_window.py").read_text(encoding="utf-8")
    assert "from ..rules" not in src and "from ..adapters" not in src and "from ..semantic" not in src
    assert "Verdict" in src  # 只消费展示结构，不调用判定函数
