"""T23 降级与重试测试：五失败情形 / 状态不推进 / 写回数 0 / 药师可见。"""

from __future__ import annotations

import json

import httpx

from inp_review.semantic.degrade import complete_with_degrade
from inp_review.semantic.gateway import ModelGateway

GOOD = json.dumps({"verdicts": [], "undecidable": [], "notes": ""})


def _gw(handler):
    return ModelGateway(base_url="http://llm.test", api_key="K", model="m", transport=httpx.MockTransport(handler))


def _ok(request):
    return httpx.Response(200, json={"choices": [{"message": {"content": GOOD}}]})


def test_success_no_degrade():
    result, state = complete_with_degrade(_gw(_ok), "x")
    assert result is not None and not state.degraded


def test_timeout_retry_then_degrade():
    calls = []

    def handler(request):
        calls.append(1)
        raise httpx.TimeoutException("t")
    result, state = complete_with_degrade(_gw(handler), "x", max_retries=2)
    assert result is None and state.degraded
    assert state.attempts == 3
    assert "未判定" in state.semantic_status and "未判定" in state.banner
    assert state.writeback_count == 0


def test_401_no_retry():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(401, json={"error": "bad key"})
    result, state = complete_with_degrade(_gw(handler), "x", max_retries=2)
    assert result is None and state.attempts == 1, "401 不重试"
    assert "凭据无效" in state.banner and state.writeback_count == 0


def test_429_5xx_retry_then_degrade():
    for status in (429, 503):
        calls = []

        def handler(request, status=status):
            calls.append(1)
            return httpx.Response(status, json={"error": "x"})
        result, state = complete_with_degrade(_gw(handler), "x", max_retries=2)
        assert result is None and state.degraded
        assert state.attempts == 3 and state.writeback_count == 0


def test_schema_fail_no_retry():
    bad = json.dumps({"verdicts": [{"order_no": "O1"}]})

    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": bad}}]})
    result, state = complete_with_degrade(_gw(handler), "x", max_retries=2)
    assert result is None and state.attempts == 1, "schema 失败不重试"
    assert "模型不可用" in state.banner and state.writeback_count == 0


def test_degrade_does_not_advance_state():
    """降级后写回请求数为 0，且批次/确认状态不变（本模块只产可见状态，不碰状态机）。"""

    def handler(request):
        raise httpx.ConnectError("down")
    _, state = complete_with_degrade(_gw(handler), "x", max_retries=1)
    assert state.writeback_count == 0
    d = state.as_dict()
    assert set(d) == {"degraded", "banner", "attempts", "error_kind", "semantic_status"}
