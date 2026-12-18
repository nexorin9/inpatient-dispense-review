"""T20 ModelGateway 测试：OpenAI-compatible 六情形 / 审计元数据 / 不落原文。"""

from __future__ import annotations

import json

import httpx
import pytest

from inp_review.semantic.gateway import GatewayError, ModelGateway

GOOD = json.dumps({
    "verdicts": [{"order_no": "O1", "rule_id": "R5", "layer": "语义层", "verdict": "拦截",
                  "basis_clause": "第三条（三）", "basis_quote": "取得相应的处方权", "confidence": 0.9}],
    "undecidable": [], "notes": "测试",
})


def _gateway(handler, tmp_path=None):
    transport = httpx.MockTransport(handler)
    return ModelGateway(base_url="http://llm.test", api_key="SECRET", model="qwen-test",
                        transport=transport, metadata_path=tmp_path / "meta.jsonl" if tmp_path else None)


def test_success_and_metadata(tmp_path):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": GOOD}}],
                                         "usage": {"prompt_tokens": 10, "completion_tokens": 20}})

    gw = _gateway(handler, tmp_path)
    result = gw.complete_json("患者术后同药不同量", system="sys")
    assert seen["url"] == "http://llm.test/v1/chat/completions"
    assert seen["auth"] == "Bearer SECRET"
    assert seen["body"]["model"] == "qwen-test"
    assert "SECRET" not in json.dumps(seen["body"])
    assert result.data["verdicts"][0]["order_no"] == "O1"
    m = result.metadata
    assert m.schema_ok is True and m.tokens_in == 10 and m.tokens_out == 20
    assert m.error_code == "" and m.degraded is False
    assert len(m.input_hash) == 24 and len(m.output_hash) == 24
    # 元数据不落原文：prompt 文本不在落盘内容里
    saved = (tmp_path / "meta.jsonl").read_text(encoding="utf-8")
    assert "患者术后" not in saved and "SECRET" not in saved


def test_401_403_no_retry():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(401, json={"error": "unauthorized"})

    gw = _gateway(handler)
    with pytest.raises(GatewayError) as e:
        gw.complete_json("x")
    assert e.value.kind == "credential" and e.value.status == 401
    assert len(calls) == 1


def test_429_5xx_retryable():
    def handler(request):
        return httpx.Response(429, json={"error": "rate limit"})

    gw = _gateway(handler)
    with pytest.raises(GatewayError) as e:
        gw.complete_json("x")
    assert e.value.kind == "retryable" and e.value.status == 429

    def handler5(request):
        return httpx.Response(503, json={"error": "down"})
    gw5 = _gateway(handler5)
    with pytest.raises(GatewayError) as e5:
        gw5.complete_json("x")
    assert e5.value.kind == "retryable"


def test_timeout_distinct_from_5xx():
    def handler(request):
        raise httpx.TimeoutException("timeout")

    gw = _gateway(handler)
    with pytest.raises(GatewayError) as e:
        gw.complete_json("x")
    assert e.value.kind == "timeout"
    assert e.value.kind != "retryable"


def test_schema_mismatch_strict():
    bad = json.dumps({"verdicts": [{"order_no": "O1"}], "undecidable": [], "notes": ""})

    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": bad}}]})

    gw = _gateway(handler)
    with pytest.raises(GatewayError) as e:
        gw.complete_json("x")
    assert e.value.kind == "schema"
    assert gw.last_metadata.schema_ok is False


def test_validate_schema_fields():
    assert ModelGateway.validate_schema(json.loads(GOOD)) is True
    assert ModelGateway.validate_schema({"verdicts": [], "notes": ""}) is False  # 缺 undecidable
    broken = json.loads(GOOD)
    broken["verdicts"][0].pop("confidence")
    assert ModelGateway.validate_schema(broken) is False
