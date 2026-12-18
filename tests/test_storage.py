"""T35 批次账持久化测试：跨天可查 / 重启后条目与回执一致 / 与原文库分库。"""

from __future__ import annotations

import time

from inp_review.storage.batch_ledger import BatchLedger, BatchRecord, ItemRecord


def test_persist_and_reopen(tmp_path):
    path = tmp_path / "ledger.sqlite3"
    yesterday = time.time() - 24 * 3600
    l = BatchLedger(path)
    l.save_batch(
        BatchRecord("B-YESTERDAY", yesterday, 2, 1.0, "v1", "已回写"),
        [ItemRecord("B-YESTERDAY", "O1", "R1", "已回写", "P", "T", "RECEIPT-1", "第二十五条"),
         ItemRecord("B-YESTERDAY", "O2", "R1", "已确认", "P", "T", "", "第三条")],
    )
    l.close()
    # 重启（新建实例）后昨日批次可查
    l2 = BatchLedger(path)
    b = l2.get_batch("B-YESTERDAY")
    assert b and b.status == "已回写" and b.catalog_version == "v1"
    items = l2.items_of("B-YESTERDAY")
    assert len(items) == 2
    assert items[0].receipt_no == "RECEIPT-1" and items[0].state == "已回写"
    l2.close()


def test_query_by_date(tmp_path):
    l = BatchLedger(tmp_path / "l.sqlite3")
    now = time.time()
    l.save_batch(BatchRecord("B-TODAY", now, 1, 1.0, "v1", "已确认"), [])
    import datetime as dt
    today = dt.datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    found = l.by_date(today)
    assert any(b.batch_no == "B-TODAY" for b in found)
    l.close()


def test_separate_from_ccr(tmp_path):
    ccr = tmp_path / "ccr.sqlite3"
    ledger = BatchLedger(tmp_path / "ledger.sqlite3")
    assert ledger.survives_ccr_cleanup(ccr)
    ledger.close()
