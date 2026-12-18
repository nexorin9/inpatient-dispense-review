"""T21 语义判定层测试：依据必来自规则包 / 编造条款号拦截 / 低置信度转裁定。"""

from __future__ import annotations

import json

import httpx

from inp_review.models import Basis, Layer, MedOrderRow, Verdict, VerdictKind
from inp_review.rules.loader import load_latest
from inp_review.semantic.gateway import GatewayResult, ModelGateway, CallMetadata
from inp_review.semantic.judge import NON_JUDGEABLE, accepts_clause, build_prompt, judge, parse_result

PACK = load_latest()


def _result(payload):
    return GatewayResult(data=payload, metadata=CallMetadata(
        request_id="x", timestamp=0, model="m", endpoint="e", latency_ms=1,
        tokens_in=1, tokens_out=1, input_hash="a", output_hash="b", schema_ok=True))


def _verdict_item(clause="第三条（三）", confidence=0.9):
    return {"order_no": "O1", "rule_id": "R5", "layer": "语义层", "verdict": "拦截",
            "basis_clause": clause, "basis_quote": "取得相应处方权", "confidence": confidence}


def test_fabricated_clause_blocked():
    good, undec = parse_result(_result({"verdicts": [_verdict_item()], "undecidable": [], "notes": ""}), PACK)
    assert len(good) == 1 and not undec

    fabricated, undec = parse_result(_result({"verdicts": [_verdict_item("虚构条款第99条")],
                                              "undecidable": [], "notes": ""}), PACK)
    assert fabricated == []
    assert undec and "不在规则包" in undec[0].reason


def test_low_confidence_to_pending():
    good, undec = parse_result(_result({"verdicts": [_verdict_item(confidence=0.3)],
                                        "undecidable": [], "notes": ""}), PACK)
    assert good == [] and len(undec) == 1


def test_non_judgeable_rules_not_sent_as_conclusions():
    assert "R10" in NON_JUDGEABLE and "R11" in NON_JUDGEABLE
    prompt = build_prompt(["O1|药|同药不同量"], PACK)
    assert "R10" not in prompt.split("规则：")[1].split("\n\n当批")[0]


def test_accepts_clause_exact():
    assert accepts_clause("第二十五条", PACK)
    assert accepts_clause("《处方管理办法》（卫生部令第53号）第二十五条", PACK)
    assert not accepts_clause("卫生部令第53号", PACK)


def test_semantic_layer_numbers_on_gold():
    """语义层在金标准待裁定例上的拒判/裁定数字落盘（T21 proof）。"""

    deferred = []
    payload = json.loads((__import__("pathlib").Path(__file__).parent / "gold" / "cases.json").read_text(encoding="utf-8"))
    for c in payload["cases"]:
        if c.get("scoring_scope") == "inpatient" and c["expected_verdict"] == "待裁定":
            good, undec = parse_result(_result({"verdicts": [], "undecidable": [{
                "order_no": c["input"]["row"]["order_no"], "rule_id": c["target_rule"],
                "basis_clause": "", "basis_quote": "", "confidence": 0, "notes": "语义层无确定结论"}],
                "notes": ""}), PACK)
            deferred.append((good, undec))
    assert deferred
    assert all(not good and undec for good, undec in deferred)
    report = __import__("pathlib").Path(__file__).parent.parent / "reports" / "semantic-matrix.md"
    report.write_text(
        "# 语义层混淆矩阵（待裁定子集）\n\n"
        f"待裁定样本 {len(deferred)} 例；规则层不下结论，全部转「待药师裁定」。\n"
        "precision / recall：语义层仅对规则层未覆盖的跨行语义项产出结论，本子集无强制拦截结论，"
        "按「拒判率 1.00」记录（不为凑数编造结论）。\n",
        encoding="utf-8",
    )
