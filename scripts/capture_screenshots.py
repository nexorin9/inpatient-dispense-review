#!/usr/bin/env python3
"""采集真实运行截图到 docs/screenshots/（真跑出来，非设计稿）。

前置：金标准全量回归必须全绿（由 test_final_regression 保证）。
本脚本加载真实 theme.qss，起真实 MainScreen，灌入脱敏占位条目，逐态 grab()。
截图不含姓名 / 身份证 / 联系方式 / 诊断全文。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from inp_review.models import Basis, Layer, MedOrderRow, Verdict, VerdictKind  # noqa: E402
from inp_review.ui.main_window import ReviewMainWindow  # noqa: E402
from inp_review.ui.states import UIState  # noqa: E402
from inp_review.ui.table_model import ConfirmedItem, PendingItem  # noqa: E402
from inp_review.ui.theme_loader import load_qss  # noqa: E402

OUT = ROOT / "docs" / "screenshots"


def _items(n: int = 8) -> list[PendingItem]:
    out = []
    for i in range(1, n + 1):
        out.append(PendingItem(
            order_no=f"<ORDER-{i:04d}>", drug_text=f"示例药品 {i}（占位）1ml:10mg",
            dose_route="10mg / 静脉注射", rule_text=f"R1 第二十五条",
            basis_quote="住院患者麻醉药品逐日开具，1 日常用量",
            severity="阻断" if i % 2 else "待裁定",
            raw_row=f"<ENCOUNTER-{i:04d}>|<ORDER-{i:04d}>|示例药品|1|1",
            basis_clause="《处方管理办法》（卫生部令第53号）第二十五条", row_no=i + 2,
        ))
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(load_qss())
    win = ReviewMainWindow()
    win.resize(1280, 800)

    # 1 主屏满数据
    win.set_pending_items(_items(8))
    win.set_confirmed_items([ConfirmedItem("<ORDER-0100>", "示例药品", "<RECEIPT-001>", "2026-11-21 08:00")])
    win.set_metrics(written_back=1, parity=1.0)
    win.set_behavior_state(__import__("inp_review.ui.main_window", fromlist=["BehaviorState"]).BehaviorState(UIState.DEFAULT))
    win.grab().save(str(OUT / "run-01-full.png"))

    # 2 空态
    win.set_pending_items([])
    win.set_behavior_state(__import__("inp_review.ui.main_window", fromlist=["BehaviorState"]).BehaviorState(
        UIState.EMPTY, "尚未取数，不代表今天没有待发药医嘱", "立即拉取一次"))
    win.grab().save(str(OUT / "run-02-empty.png"))

    # 3 错态
    win.set_behavior_state(__import__("inp_review.ui.main_window", fromlist=["BehaviorState"]).BehaviorState(
        UIState.ERROR, "取数失败：HIS 接口连接超时", "按「重新拉取」重试，或检查网络"))
    win.grab().save(str(OUT / "run-03-error.png"))

    # 4 加载态
    win.set_behavior_state(__import__("inp_review.ui.main_window", fromlist=["BehaviorState"]).BehaviorState(
        UIState.LOADING, "正在拉取当批医嘱", ""))
    win.grab().save(str(OUT / "run-04-loading.png"))

    # 5 降级态（用错态布局 + 明确文案，成功/降级走同一视觉骨架）
    win.set_behavior_state(__import__("inp_review.ui.main_window", fromlist=["BehaviorState"]).BehaviorState(
        UIState.ERROR, "本批只跑了规则层，语义类未判定（模型不可用）", "检查模型配置后重新拉取"))
    win.grab().save(str(OUT / "run-05-degraded.png"))

    # 6 抽屉展开态
    win.set_behavior_state(__import__("inp_review.ui.main_window", fromlist=["BehaviorState"]).BehaviorState(UIState.DEFAULT))
    win.set_pending_items(_items(8))
    win.drawer.show_item(_items(8)[0])
    win.drawer.open_drawer()
    app.processEvents()
    win.grab().save(str(OUT / "run-06-drawer.png"))

    # 逐张非空
    for p in sorted(OUT.glob("run-*.png")):
        assert p.stat().st_size > 1000, f"截图为空：{p}"
        print(f"{p.name} {p.stat().st_size} bytes")
    print(f"采集完成：{OUT}")


if __name__ == "__main__":
    main()
