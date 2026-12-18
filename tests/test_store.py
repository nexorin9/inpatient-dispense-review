"""T14 原文库存储层测试：WAL / put-get 往返 / 同批次重放不增行 / 行级索引。"""

from __future__ import annotations

from inp_review.ccr.store import CcrStore, compute_key


def _put(store, row_no=3, order="<ORDER-0001>", content="原始医嘱行|A|B"):
    return store.put(batch_no="B-001", source_row_no=row_no, encounter_no="<E-001>",
                     order_no=order, drug_code="<DRUG-101>", content=content,
                     catalog_ref="<DRUG-101> 麻醉药品 v1")


def test_wal_enabled(tmp_path):
    store = CcrStore(tmp_path / "ccr.sqlite3")
    assert store.journal_mode() == "wal"
    store.close()


def test_put_get_roundtrip_all_fields(tmp_path):
    store = CcrStore(tmp_path / "ccr.sqlite3")
    rid = _put(store)
    row = store.get_by_row_id(rid)
    assert row.batch_no == "B-001"
    assert row.source_row_no == 3
    assert row.order_no == "<ORDER-0001>"
    assert row.encounter_no == "<E-001>"
    assert row.drug_code == "<DRUG-101>"
    assert row.content == "原始医嘱行|A|B"
    assert row.expire_at > row.created_at
    store.close()


def test_replay_same_batch_no_new_rows(tmp_path):
    store = CcrStore(tmp_path / "ccr.sqlite3")
    rid1 = _put(store)
    rid2 = _put(store)
    assert rid1 == rid2
    assert store.count() == 1
    store.close()


def test_row_level_index_lookup(tmp_path):
    store = CcrStore(tmp_path / "ccr.sqlite3")
    rid = _put(store)
    found = store.get_by_key(source_row_no=3, encounter_no="<E-001>", order_no="<ORDER-0001>")
    assert found and found.row_id == rid
    assert store.get_by_key(source_row_no=3, encounter_no="<E-999>", order_no="<ORDER-0001>") is None
    store.close()


def test_compute_key_is_24_hex():
    key = compute_key(b"hello world")
    assert len(key) == 24
    assert all(c in "0123456789abcdef" for c in key)
    assert compute_key(b"hello world") == key
