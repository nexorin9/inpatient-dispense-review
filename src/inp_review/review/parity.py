"""对拍闸门：压缩 vs 不压缩 待确认条目集合一致率 ≥0.95，低于阈值非零退出。

源 headroom/evals/__main__.py:299-303 的 accuracy_preservation_rate < 0.9 ⇒ exit(1)
在本产品取 0.95，度量对象改为「待确认条目集合一致率」（按 order_no + rule_id 配对）。

不一致条目必须逐条列出并落漏判清单：
- 基线有而压缩无（漏判风险，最高优先级）
- 压缩有而基线无（多报）

差异原因分类供 T11/T12 定位该修哪一处：门控误跳 / 密度误判 / 取回失败 / 语义层差异。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..adapters.file_drop import load_drug_catalog, load_orders
from ..dispatch.gate import apply_gate
from ..dispatch.router import dispatch_rows
from .baseline import BaselineItem, items_from_rows

DEFAULT_THRESHOLD = 0.95


@dataclass
class ParityReport:
    """对拍报告。"""

    baseline_count: int
    compressed_count: int
    common: int
    missed: list[BaselineItem] = field(default_factory=list)   # 基线有、压缩无（漏判风险）
    extra: list[BaselineItem] = field(default_factory=list)    # 压缩有、基线无（多报）
    reasons: dict[str, list[str]] = field(default_factory=dict)
    threshold: float = DEFAULT_THRESHOLD

    @property
    def agreement(self) -> float:
        """一致率 = 交集 / 基线条目集合（以基线为真值）。"""

        if self.baseline_count == 0:
            return 1.0 if not self.extra else 0.0
        return self.common / self.baseline_count

    @property
    def passed(self) -> bool:
        return self.agreement >= self.threshold

    def as_dict(self) -> dict[str, object]:
        return {
            "baseline_count": self.baseline_count,
            "compressed_count": self.compressed_count,
            "common": self.common,
            "agreement": round(self.agreement, 4),
            "threshold": self.threshold,
            "passed": self.passed,
            "missed": [i.as_dict() for i in self.missed],
            "extra": [i.as_dict() for i in self.extra],
            "reasons": self.reasons,
        }


def compare_sets(baseline: list[BaselineItem], compressed: list[BaselineItem],
                 *, threshold: float = DEFAULT_THRESHOLD,
                 skipped_rows: set[int] | None = None) -> ParityReport:
    """比对两条路径的待确认条目集合。"""

    base_pairs = {i.pair for i in baseline}
    comp_pairs = {i.pair for i in compressed}
    common = base_pairs & comp_pairs
    missed = [i for i in baseline if i.pair not in comp_pairs]
    extra = [i for i in compressed if i.pair not in base_pairs]

    reasons: dict[str, list[str]] = {"门控误跳": [], "密度误判": [], "取回失败": [], "语义层差异": []}
    skipped_rows = skipped_rows or set()
    for item in missed:
        # 差异原因分类：行号可在 order_no 里回指（<ORDER-0001>）；用集合标记推断
        label = f"{item.order_no} / {item.rule_id}"
        if "<ORDER-" in item.order_no:
            try:
                no = int(item.order_no.split("-")[1].rstrip(">"))
            except (IndexError, ValueError):
                no = -1
            if no in skipped_rows:
                reasons["门控误跳"].append(label)
                continue
            reasons["密度误判"].append(label)
        else:
            reasons["语义层差异"].append(label)
    for item in extra:
        reasons["语义层差异"].append(f"{item.order_no} / {item.rule_id}（多报）")

    return ParityReport(
        baseline_count=len(base_pairs), compressed_count=len(comp_pairs), common=len(common),
        missed=missed, extra=extra, reasons=reasons, threshold=threshold,
    )


def run_parity(
    orders_path: str | Path,
    catalog_path: str | Path,
    *,
    threshold: float = DEFAULT_THRESHOLD,
    gate_threshold: float = 0.35,
    out_report: str | Path | None = None,
    **kwargs,
) -> ParityReport:
    """同批跑基线 + 压缩路径，产出对拍报告。

    压缩路径 = 与 engine.run_slice 相同的门控（密度阈值）后行集，但复用同一个
    items_from_rows 判定函数，确保「唯一差别是上下文构造方式」。
    """

    rows = load_orders(orders_path)
    catalog = load_drug_catalog(catalog_path)
    baseline = items_from_rows(rows, catalog, **kwargs)

    entries = dispatch_rows(rows)
    gate = apply_gate(entries, gate_threshold)
    kept_rows = [e.row for e in gate.kept]
    compressed = items_from_rows(kept_rows, catalog, **kwargs)
    skipped_nos = {s.source_row_no for s in gate.skipped}

    report = compare_sets(baseline, compressed, threshold=threshold, skipped_rows=skipped_nos)
    if out_report:
        path = Path(out_report)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def render_markdown(report: ParityReport) -> str:
    lines = [
        "# 压缩 vs 不压缩 对拍报告",
        "",
        "| 指标 | 值 |",
        "|---|---|",
        f"| 基线待确认条目 | {report.baseline_count} |",
        f"| 压缩路径待确认条目 | {report.compressed_count} |",
        f"| 交集 | {report.common} |",
        f"| 条目集合一致率 | {report.agreement:.4f} |",
        f"| 门槛 | ≥{report.threshold:.2f} |",
        f"| 结论 | {'通过' if report.passed else '未通过（拒绝静默出清单）'} |",
        "",
        "## 漏判清单（基线有、压缩无，最高优先级）",
        "",
    ]
    if report.missed:
        lines += ["| 医嘱号 | 规则 | 依据条款 |", "|---|---|---|"]
        lines += [f"| {i.order_no} | {i.rule_id} | {i.basis_clause} |" for i in report.missed]
    else:
        lines.append("无。")
    lines += ["", "## 多报清单（压缩有、基线无）", ""]
    lines += [f"- {i.order_no} / {i.rule_id}" for i in report.extra] or ["无。"]
    lines += ["", "## 差异原因分类", ""]
    for kind, items in report.reasons.items():
        lines.append(f"- {kind}：{len(items)} 条" + ("：" + "、".join(items) if items else ""))
    return "\n".join(lines) + "\n"
