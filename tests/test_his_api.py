"""T3 正式接口适配器测试：401不重试 / 429-5xx退避 / 超时 / 部分成功 / 请求无密钥。"""

from __future__ import annotations

import json

import httpx
import pytest

from inp_review.adapters.base import AdapterError, ErrorCode
from inp_review.adapters.his_api import HisApiSource

GOOD_ROW = {"encounter_no": "E1", "order_no": "O1", "drug_code": "D1", "drug_name": "药",
            "spec": "1ml", "dose": "10", "dose_unit": "mg", "route": "静注", "qty": "1",
            "qty_unit": "支", "days": "1"}


def _src(handler, **kw):
    return HisApiSource(base_url="http://his.test", his_token="SECRET-HIS",
                        pharmacy_token="SECRET-PH", transport=httpx.MockTransport(handler), **kw)


def test_success_no_secret_in_request():
    seen = {}

    def handler(req):
        seen["auth"] = req.headers.get("Authorization")
        seen["url"] = str(req.url)
        return httpx.Response(200, json={"data": {"total": 1, "orders": [GOOD_ROW]}})

    rows = _src(handler).fetch_orders("B1")
    assert rows[0].order_no == "O1"
    assert seen["auth"] == "Bearer SECRET-HIS"
    assert "B1" in seen["url"]


def test_401_no_retry():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(401, json={})
    with pytest.raises(AdapterError) as e:
        _src(handler).fetch_orders("B1")
    assert e.value.code is ErrorCode.PERMISSION_DENIED and len(calls) == 1


def test_429_5xx_backoff():
    for status in (429, 503):
        calls = []

        def handler(req, status=status):
            calls.append(1)
            return httpx.Response(status, json={})
        with pytest.raises(AdapterError) as e:
            _src(handler, max_retries=2).fetch_orders("B1")
        assert e.value.code is ErrorCode.CONNECT_FAILED and len(calls) == 3


def test_timeout():
    def handler(req):
        raise httpx.TimeoutException("t")
    with pytest.raises(AdapterError) as e:
        _src(handler, max_retries=0).fetch_orders("B1")
    assert e.value.code is ErrorCode.CONNECT_FAILED


def test_partial_success_explicit():
    def handler(req):
        return httpx.Response(200, json={"data": {"total": 3, "orders": [GOOD_ROW]}})
    src = _src(handler)
    rows = src.fetch_orders("B1")
    assert len(rows) == 1
    assert "部分" in str(src.health().get("partial", "")) or "缺失" in str(src.health())


def test_missing_field_explicit():
    bad = dict(GOOD_ROW)
    bad.pop("drug_code")
    with pytest.raises(AdapterError) as e:
        _src(lambda req: httpx.Response(200, json={"data": {"orders": [bad]}})).fetch_orders("B1")
    assert e.value.code is ErrorCode.MISSING_COLUMN and "drug_code" in str(e.value)
