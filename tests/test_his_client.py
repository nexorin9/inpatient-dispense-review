"""T31 出站写回客户端测试：幂等键 / 回执 / 字段规范 / 未确认不写。"""

from __future__ import annotations

import json

import httpx
import pytest

from inp_review.review.confirm import ACTOR_PHARMACIST, ConfirmLedger, ItemState
from inp_review.writeback.his_client import (
    REQUIRED_REQUEST_FIELDS, ConfirmedItem, HisWritebackClient, idempotency_key,
)


def _item(order="O1", rule="R1"):
    return ConfirmedItem(
        batch_no="B1", order_no=order, rule_id=rule,
        basis_clause="第二十五条", basis_quote="逐日开具1日常量", layer="规则层",
        pharmacist_code="<PHARM-01>", pharmacist_confirmed_at="2026-11-21T08:00:00",
        catalog_version="v1", confidence=0.95,
    )


def _ledger_confirmed():
    l = ConfirmLedger()
    l.register("O1", "R1")
    l.transition("O1", "R1", ItemState.CONFIRMED, actor=ACTOR_PHARMACIST)
    return l


def test_idempotency_key_format():
    key = idempotency_key("B1", "O1", "R1")
    assert len(key) == 64 and all(c in "0123456789abcdef" for c in key)
    assert key == idempotency_key("B1", "O1", "R1")
    assert key != idempotency_key("B1", "O2", "R1")


def test_writeback_request_fields_and_headers():
    seen = {}

    def handler(req):
        seen["headers"] = dict(req.headers)
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"receipt_no": "<RECEIPT-001>"})

    client = HisWritebackClient(base_url="http://his.test", api_token="SECRET", transport=httpx.MockTransport(handler))
    result = client.write(_item(), ledger=_ledger_confirmed())
    assert result.ok and result.receipt_no == "<RECEIPT-001>"
    headers_lower = {k.lower(): v for k, v in seen["headers"].items()}
    assert headers_lower["idempotency-key"] == idempotency_key("B1", "O1", "R1")
    assert headers_lower["authorization"] == "Bearer SECRET"
    assert set(seen["body"]) == set(REQUIRED_REQUEST_FIELDS)
    assert "SECRET" not in json.dumps(seen["body"])


def test_same_key_replay_no_second_intervention():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(200, json={"receipt_no": "<RECEIPT-001>"})

    client = HisWritebackClient(base_url="http://his.test", transport=httpx.MockTransport(handler))
    l = _ledger_confirmed()
    r1 = client.write(_item(), ledger=l)
    r2 = client.write(_item(), ledger=l)
    assert r1.ok and r2.ok
    assert r1.receipt_no == r2.receipt_no
    assert len(calls) == 1, "同键重投不产生第二条留痕"


def test_unconfirmed_not_written():
    def handler(req):
        return httpx.Response(200, json={"receipt_no": "R"})

    client = HisWritebackClient(base_url="http://his.test", transport=httpx.MockTransport(handler))
    pending = ConfirmLedger()
    pending.register("O1", "R1")  # 仍待确认
    result = client.write(_item(), ledger=pending)
    assert not result.ok and result.error_code == "E_UNCONFIRMED"


def test_missing_receipt_is_failure():
    client = HisWritebackClient(base_url="http://his.test",
                                transport=httpx.MockTransport(lambda req: httpx.Response(200, json={})))
    result = client.write(_item(), ledger=_ledger_confirmed())
    assert not result.ok and result.error_code == "E_RECEIPT_MISSING"
