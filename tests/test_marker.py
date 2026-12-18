"""T15 幂等 put + 检索标记测试：同 hash 重存不增行 / 标记可解析回行号医嘱号 / 冲突抛错。"""

from __future__ import annotations

import pytest

from inp_review.ccr.marker import marker_for, parse_marker, resolve_marker
from inp_review.ccr.store import CcrStore


def _store(tmp_path):
    s = CcrStore(tmp_path / "ccr.sqlite3")
    s.put(batch_no="B1", source_row_no=5, encounter_no="E1", order_no="O1",
          drug_code="D1", content="原文|5")
    return s


def test_marker_roundtrip(tmp_path):
    s = _store(tmp_path)
    m = marker_for(1)
    assert m == "<<row:1>>"
    assert parse_marker(m) == 1
    assert parse_marker("<<ccr:deadbeef>>") is None
    assert resolve_marker(m, s) == (5, "O1")
    s.close()


def test_same_hash_same_content_idempotent(tmp_path):
    s = _store(tmp_path)
    rid = s.put(batch_no="B1", source_row_no=5, encounter_no="E1", order_no="O1",
                drug_code="D1", content="原文|5")
    assert rid == 1 and s.count() == 1
    s.close()


def test_conflict_hash_content_fails_loudly(tmp_path):
    s = _store(tmp_path)
    with pytest.raises(ValueError, match="幂等冲突"):
        s.put(batch_no="B1", source_row_no=5, encounter_no="E1", order_no="O1",
              drug_code="D1", content="原文|5|被改写")
    s.close()
