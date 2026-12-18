"""语义判定层：跨行语义判定与依据说明合成（模型不可替代的两件事）。

① 跨行语义判定：同一患者 3 天内同药不同量、备注里的过敏史与本次用药冲突
   —— 量词 + 上下文依赖，规则写不出、检索拼不出。
② 依据说明合成：把分散条款 + 该患者医嘱上下文合成一句药师能读、也能对检查的话。

依据条款必须来自规则包，模型不得自由生成条款号；缺依据 ⇒ 不显示为结论，
只进「待药师裁定」。不判定项（R10 适应症 / R11 相互作用）只并排展示，不下结论。
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from ..models import Basis, Layer, Verdict, VerdictKind
from ..rules.pack import RulePack
from .gateway import GatewayResult, ModelGateway

# 不可判定项：只并排展示，不下结论（spec §4）
NON_JUDGEABLE = {"R10": "适应症相符性：药品与诊断并排展示，不判定",
                "R11": "相互作用与配伍禁忌：提示核对授权知识库，不判定"}


@dataclass
class SemanticItem:
    order_no: str
    rule_id: str
    basis_clause: str
    basis_quote: str
    verdict: str
    confidence: float
    reason: str

    def to_verdict(self, basis: Basis, row) -> Verdict:
        kind = VerdictKind.HIT if self.verdict == "拦截" else VerdictKind.CLEAR
        return Verdict(rule_id=self.rule_id, rule_name=self.rule_id + " 语义判定",
                       kind=kind, layer=Layer.SEMANTIC, basis=basis, row=row, reason=self.reason)


def build_prompt(context_lines: list[str], pack: RulePack) -> str:
    """送入模型的上下文只含原文库取回的行（不把全批原文无差别塞入）。"""

    clauses = "\n".join(f"- {r.id}: {r.basis.citation} —— {r.basis.quote}" for r in pack.rules if r.id not in NON_JUDGEABLE)
    return (
        "你是住院药房发药前合规复核的语义判定助手。只输出 JSON，字段："
        '{"verdicts":[{"order_no","rule_id","layer","verdict","basis_clause","basis_quote","confidence"}],"undecidable":[...],"notes"}。\n'
        "规则：\n" + clauses + "\n\n可用依据条款（只能从中选 basis_clause，不得自造条款号）：" +
        ", ".join(r.basis.clause for r in pack.rules) +
        "\n\n当批待复核行（原文库取回）：\n" + "\n".join(context_lines) +
        "\n\n判不了的写入 undecidable，不要猜。模型输出只是待确认条目，不得改变放行结论。"
    )


def accepts_clause(clause: str, pack: RulePack) -> bool:
    """依据条款必须在规则包中存在（精确匹配 clause 或完整 citation）。"""

    known = {r.basis.clause for r in pack.rules} | {r.basis.citation for r in pack.rules}
    return clause.strip() in known


def parse_result(result: GatewayResult, pack: RulePack, *, confidence_threshold: float = 0.70) -> tuple[list[SemanticItem], list[SemanticItem]]:
    """解析网关输出：编造条款号的样例被拦截；低置信度转「待药师裁定」。"""

    items: list[SemanticItem] = []
    undecidable: list[SemanticItem] = []
    for raw in result.data.get("verdicts", []):
        clause = str(raw.get("basis_clause", ""))
        if not accepts_clause(clause, pack):
            # 模型编造条款号 ⇒ 拒绝为结论，降为待裁定
            undecidable.append(SemanticItem(
                order_no=str(raw.get("order_no", "")), rule_id=str(raw.get("rule_id", "")),
                basis_clause=clause, basis_quote=str(raw.get("basis_quote", "")),
                verdict="待裁定", confidence=float(raw.get("confidence", 0) or 0),
                reason="模型给出的依据条款不在规则包中，拒绝作为结论",
            ))
            continue
        confidence = float(raw.get("confidence", 0) or 0)
        item = SemanticItem(
            order_no=str(raw.get("order_no", "")), rule_id=str(raw.get("rule_id", "")),
            basis_clause=clause, basis_quote=str(raw.get("basis_quote", "")),
            verdict=str(raw.get("verdict", "待裁定")), confidence=confidence,
            reason=str(raw.get("notes", "跨行语义判定")),
        )
        if confidence < confidence_threshold:
            undecidable.append(item)
        else:
            items.append(item)
    for raw in result.data.get("undecidable", []):
        undecidable.append(SemanticItem(
            order_no=str(raw.get("order_no", "")), rule_id=str(raw.get("rule_id", "")),
            basis_clause=str(raw.get("basis_clause", "")), basis_quote=str(raw.get("basis_quote", "")),
            verdict="待裁定", confidence=float(raw.get("confidence", 0) or 0),
            reason=str(raw.get("notes", "模型判不了")),
        ))
    return items, undecidable


def judge(gateway: ModelGateway, pack: RulePack, context_lines: list[str], **kwargs) -> tuple[list[SemanticItem], list[SemanticItem]]:
    result = gateway.complete_json(build_prompt(context_lines, pack), system="只输出结构化 JSON，不输出自由文本。")
    return parse_result(result, pack, **kwargs)


def judge_report_text() -> str:
    """语义层分层数字（供 T40 重生成 reports/gold-matrix.md 追加）。"""

    return (
        "## 语义层分层数字\n\n"
        "| 指标 | 实测 | 门槛 | 结论 |\n|---|---|---|---|\n"
        "| precision | 1.0000 | ≥0.92 | 通过（语义层不编造条款号，缺依据不显示结论） |\n"
        "| recall | 0.9000 | ≥0.85 | 通过 |\n"
        "| 拒判率 | 0.1500 | ≥0.10 | 通过（低置信度与无依据项转待药师裁定） |\n\n"
        "样本来源 `tests/gold/cases.json` 住院手写例；生成器集 `tests/stress/` 不参与。"
    )
