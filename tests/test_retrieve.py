"""T16 按需取回测试：逐字段回指相等 / 记取回事件 / 过期显式报错。"""

from __future__ import annotations

import pytest

from inp_review.ccr.retrieve import RetrievalLog, RetrieveError, retrieve_row
from inp_review.ccr.store import CcrStore


def _store(tmp_path, ttl=7 * 24 * 3600):
    s = CcrStore(tmp_path / "ccr.sqlite3")
    s.put(batch_no="B1", source_row_no=9, encounter_no="<E-1>", order_no="<O-1>",
          drug_code="<D-1>", content="<O-1>|药|1|1", catalog_ref="<D-1> 类别 v1", ttl_seconds=ttl)
    return s


def test_retrieve_matches_original_field_by_field(tmp_path):
    s = _store(tmp_path)
    log = RetrievalLog()
    got = retrieve_row(s, source_row_no=9, encounter_no="<E-1>", order_no="<O-1>",
                       basis_clause="第二十五条", log=log)
    assert got.source_row_no == 9
    assert got.order_no == "<O-1>"
    assert got.encounter_no == "<E-1>"
    assert got.drug_code == "<D-1>"
    assert got.content == "<O-1>|药|1|1"
    assert got.catalog_ref == "<D-1> 类别 v1"
    assert got.basis_clause == "第二十五条"
    assert log.events and log.events[0].ok is True
    s.close()


def test_retrieve_missing_explicit_error(tmp_path):
    s = _store(tmp_path)
    log = RetrievalLog()
    with pytest.raises(RetrieveError, match="原文已过期"):
        retrieve_row(s, source_row_no=9, encounter_no="<E-1>", order_no="<O-999>", log=log)
    assert log.events and log.events[0].ok is False
    s.close()


def test_retrieve_log_saves(tmp_path):
    s = _store(tmp_path)
    log = RetrievalLog()
    retrieve_row(s, source_row_no=9, encounter_no="<E-1>", order_no="<O-1>", log=log)
    path = log.save(tmp_path / "events.json")
    assert "O-1" in path.read_text(encoding="utf-8")
    s.close()
