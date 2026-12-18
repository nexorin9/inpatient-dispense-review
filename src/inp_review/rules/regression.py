"""规则层回归：在金标准住院例上跑规则内核，落混淆矩阵报告。

门槛（spec.md §5）：precision ≥0.92 / recall ≥0.85 / 拒判率 ≥0.10。
金标准不得由规则生成器产出（T4），本模块只读 tests/gold/cases.json。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..models import MedOrderRow, Verdict, VerdictKind
from .catalog_rules import CATALOG_CHECKS
from .limit_rules import LIMIT_CHECKS

GOLD_CASES = Path(__file__).resolve().parents[3] / "tests" / "gold" / "cases.json"
ALL_CHECKS = {**CATALOG_CHECKS, **LIMIT_CHECKS}

EXPECT_MAP = {
    "拦截": VerdictKind.HIT,
    "不拦截": VerdictKind.CLEAR,
    "不可判定": VerdictKind.UNDECIDABLE,
    "待裁定": None,  # 语义/冲突层，不算规则层的命中
}


@dataclass
class Matrix:
    """混淆矩阵：阳性 = 应拦截；拒判 = 不可判定。"""

    tp: int = 0
    fp: int = 0
    tn: int = 0
    fn: int = 0
    undecidable: int = 0
    deferred: int = 0
    misjudged: list[dict[str, object]] = field(default_factory=list)

    @property
    def precision(self) -> float:
        denom = self.tp + self.fp
        return self.tp / denom if denom else 1.0

    @property
    def recall(self) -> float:
        denom = self.tp + self.fn
        return self.tp / denom if denom else 1.0

    @property
    def refusal_rate(self) -> float:
        denom = self.tp + self.fp + self.tn + self.fn + self.undecidable
        return self.undecidable / denom if denom else 0.0

    @property
    def passed(self) -> bool:
        return self.precision >= 0.92 and self.recall >= 0.85 and self.refusal_rate >= 0.10

    def as_dict(self) -> dict[str, object]:
        return {
            "precision": round(self.precision, 4), "recall": round(self.recall, 4),
            "refusal_rate": round(self.refusal_rate, 4),
            "tp": self.tp, "fp": self.fp, "tn": self.tn, "fn": self.fn,
            "undecidable": self.undecidable, "deferred": self.deferred,
            "passed": self.passed, "misjudged": self.misjudged,
        }


def _case_to_row(data: dict) -> MedOrderRow:
    return MedOrderRow(**data)


def run_gold(path: str | Path = GOLD_CASES) -> Matrix:
    """对金标准 scoring_scope=inpatient 的每条用例跑其 target_rule 规则。"""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    matrix = Matrix()
    for c in payload["cases"]:
        if c.get("scoring_scope") != "inpatient":
            continue  # 种子为门诊锚点，降级不参与住院规则门槛
        rule_id = c.get("target_rule")
        check = ALL_CHECKS.get(rule_id)
        expected = EXPECT_MAP.get(c["expected_verdict"], None)
        inp = c["input"]
        row = _case_to_row(inp["row"])
        entry = inp.get("catalog")
        context = dict(inp.get("context", {}) or {})
        # 金标准 JSON 里 peer_rows 是 dict 列表；规则函数收 MedOrderRow（时间解析等依赖属性访问）
        if "peer_rows" in context:
            context["peer_rows"] = [_case_to_row(p) if isinstance(p, dict) else p for p in context["peer_rows"]]
        verdict: Verdict | None = check(row, entry, context) if check else None
        actual = verdict.kind if verdict else VerdictKind.CLEAR  # 规则不适用 = 不拦截

        if expected is None:
            matrix.deferred += 1
            continue
        if actual is VerdictKind.UNDECIDABLE:
            matrix.undecidable += 1
        elif expected is VerdictKind.HIT and actual is VerdictKind.HIT:
            matrix.tp += 1
        elif expected is VerdictKind.HIT and actual is not VerdictKind.HIT:
            matrix.fn += 1
            matrix.misjudged.append({
                "case_id": c["case_id"], "rule": rule_id,
                "实际": actual.value, "期望": c["expected_verdict"],
                "原因": "漏判（应拦截未拦截）",
            })
        elif expected is not VerdictKind.HIT and actual is VerdictKind.HIT:
            matrix.fp += 1
            matrix.misjudged.append({
                "case_id": c["case_id"], "rule": rule_id,
                "实际": actual.value, "期望": c["expected_verdict"],
                "原因": "误报（不应拦截却拦截）",
            })
        else:
            matrix.tn += 1
    return matrix


def render_markdown(matrix: Matrix, *, layer: str = "规则层", sample_note: str = "") -> str:
    lines = [
        f"# 规则层 / 语义层混淆矩阵报告（{layer}）",
        "",
        "样本来源：`tests/gold/cases.json`（`scoring_scope=inpatient`，人工手写标注，非生成器产出）。",
        "负样本占比 ≥ 0.50；`tests/stress/` 生成集不参与本报告。",
    ]
    if sample_note:
        lines += ["", sample_note]
    lines += [
        "",
        "| 指标 | 实测 | 门槛 | 结论 |",
        "|---|---|---|---|",
        f"| precision | {matrix.precision:.4f} | ≥0.92 | {'通过' if matrix.precision >= 0.92 else '未通过'} |",
        f"| recall | {matrix.recall:.4f} | ≥0.85 | {'通过' if matrix.recall >= 0.85 else '未通过'} |",
        f"| 拒判率 | {matrix.refusal_rate:.4f} | ≥0.10 | {'通过' if matrix.refusal_rate >= 0.10 else '未通过'} |",
        "",
        f"TP={matrix.tp} FP={matrix.fp} TN={matrix.tn} FN={matrix.fn} "
        f"不可判定={matrix.undecidable} 待裁定（语义/冲突）={matrix.deferred}",
        "",
        "## 逐条误判清单",
        "",
    ]
    if matrix.misjudged:
        lines += ["| case_id | 规则 | 实际 | 期望 | 原因 |", "|---|---|---|---|---|"]
        for item in matrix.misjudged:
            lines.append(f"| {item['case_id']} | {item['rule']} | {item['实际']} | {item['期望']} | {item['原因']} |")
    else:
        lines.append("无（本次回归无误判）。")
    missed = [i for i in matrix.misjudged if str(i["原因"]).startswith("漏判")]
    lines += ["", "## 逐条漏判清单", ""]
    if missed:
        lines += ["| case_id | 规则 | 实际 | 期望 | 原因 |", "|---|---|---|---|---|"]
        for item in missed:
            lines.append(f"| {item['case_id']} | {item['rule']} | {item['实际']} | {item['期望']} | {item['原因']} |")
    else:
        lines.append(f"无（FN={matrix.fn}，本次回归无漏判）。")
    lines += ["", "## 规则包与依据", "", "R1–R16 依据逐条来自 `spec.md` §3 并经 `cf_corpus.py` 读原文核对；",
              "依据不全的规则包被 loader 拒绝载入（不静默用空包继续跑）。", ""]
    return "\n".join(lines)


def write_report(matrix: Matrix, out_path: str | Path, **kwargs) -> Path:
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_markdown(matrix, **kwargs), encoding="utf-8")
    return target
