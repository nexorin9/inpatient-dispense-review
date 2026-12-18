"""T17 TTL 惰性清理测试：7 天过期清理 / 未过期保留 / 批次账与报告不受影响。"""

from __future__ import annotations

import time

from inp_review.ccr.store import TTL_SECONDS, CcrStore


def test_ttl_lazy_cleanup(tmp_path):
    s = CcrStore(tmp_path / "ccr.sqlite3")
    # 一条立即过期，一条 7 天后过期
    s.put(batch_no="B1", source_row_no=1, encounter_no="E", order_no="OLD",
          drug_code="D", content="旧原文", ttl_seconds=-1)
    s.put(batch_no="B1", source_row_no=2, encounter_no="E", order_no="NEW",
          drug_code="D", content="新原文", ttl_seconds=TTL_SECONDS)
    assert s.count() == 2
    removed = s.cleanup_expired()
    assert removed == 1
    assert s.count() == 1
    assert s.get_by_key(source_row_no=1, encounter_no="E", order_no="OLD") is None
    assert s.get_by_key(source_row_no=2, encounter_no="E", order_no="NEW") is not None
    s.close()


def test_cleanup_preserves_reports_and_ledger(tmp_path):
    """清理只删原文库；批次账与 reports/ 下落盘文件不动。"""

    ledger = tmp_path / "ledger.json"
    ledger.write_text('{"batch_no":"B1","status":"已回写"}', encoding="utf-8")
    report = tmp_path / "gold-matrix.md"
    report.write_text("precision 1.0", encoding="utf-8")
    s = CcrStore(tmp_path / "ccr.sqlite3")
    s.put(batch_no="B1", source_row_no=1, encounter_no="E", order_no="O",
          drug_code="D", content="x", ttl_seconds=-1)
    s.cleanup_expired()
    assert ledger.exists() and "已回写" in ledger.read_text(encoding="utf-8")
    assert report.exists() and "precision 1.0" in report.read_text(encoding="utf-8")
    s.close()


def test_capacity_stats(tmp_path):
    s = CcrStore(tmp_path / "ccr.sqlite3")
    for i in range(20):
        s.put(batch_no="B", source_row_no=i, encounter_no="E", order_no=f"O{i}",
              drug_code="D", content=f"原文{i}")
    stats = s.stats()
    assert stats["rows"] == 20
    assert stats["content_bytes"] > 0
    assert stats["db_bytes"] > 0
    s.close()
