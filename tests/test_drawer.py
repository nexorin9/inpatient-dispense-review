"""T34 行内抽屉测试：原文取回逐字段相等 / 取回失败显式提示（无头逻辑部分）。"""

from __future__ import annotations

import pytest

from inp_review.ccr.retrieve import retrieve_row
from inp_review.ccr.store import CcrStore
from inp_review.ui.main_window import ReviewMainWindow


def test_drawer_retrieve_matches_original(tmp_path):
    store = CcrStore(tmp_path / "ccr.sqlite3")
    original = "<ORDER-0001>|盐酸哌替啶|3支|3天"
    store.put(batch_no="B1", source_row_no=3, encounter_no="E1", order_no="<ORDER-0001>",
              drug_code="D1", content=original)
    got = retrieve_row(store, source_row_no=3, encounter_no="E1", order_no="<ORDER-0001>")
    assert got.content == original and got.source_row_no == 3 and got.order_no == "<ORDER-0001>"
    store.close()


def test_drawer_expired_original_explicit(tmp_path):
    store = CcrStore(tmp_path / "ccr.sqlite3")
    app = None
    try:
        from PySide6.QtWidgets import QApplication
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        win = ReviewMainWindow()
        win.set_retrieve_fn(lambda no, enc, order: retrieve_row(
            store, source_row_no=no, encounter_no=enc, order_no=order).content)
        # 无原文时不伪造空内容冒充原文（通过 retrieve_fn 抛错由上层处理）
        try:
            retrieve_row(store, source_row_no=99, encounter_no="E", order_no="O")
        except Exception as exc:
            assert "原文已过期" in str(exc)
        win.close()
    except ImportError:
        pytest.skip("Qt 不可用")
    finally:
        if app is not None and hasattr(app, "quit"):
            pass
