"""判定表落盘：CSV（Excel 可直接打开，utf-8-sig 带 BOM）。

每行都带：医嘱号 + 规则 id + 依据条款 + 依据短引 + 原始医嘱行 + 行号，
药师可逐条对回原始提药单。
"""

from __future__ import annotations

import csv
from pathlib import Path

from ..models import Verdict, VerdictKind

VERDICT_COLUMNS = [
    "住院号",
    "医嘱号",
    "药品名称",
    "规格",
    "药品类别",
    "源行号",
    "规则编号",
    "规则名称",
    "判定",
    "判定层级",
    "依据文件",
    "文号",
    "条款",
    "依据短引",
    "补充依据",
    "命中说明",
    "原始医嘱行",
]


def _row_for(verdict: Verdict, catalog_class: str = "") -> list[str]:
    row = verdict.row
    basis = verdict.basis
    extra = verdict.extra_basis.citation if verdict.extra_basis else ""
    return [
        row.encounter_no,
        row.order_no,
        row.drug_name,
        row.spec,
        catalog_class,
        str(row.source_row_no),
        verdict.rule_id,
        verdict.rule_name,
        verdict.kind.value,
        verdict.layer.value,
        basis.doc,
        basis.doc_no,
        basis.clause,
        basis.quote,
        extra,
        verdict.reason,
        row.raw_row,
    ]


def write_verdicts_csv(verdicts: list[Verdict], out_path: str | Path, *,
                       catalog_class_of: dict[str, str] | None = None) -> Path:
    """写判定表；只写命中与不可判定条目（不拦截项不打扰药师）。

    返回落盘路径。
    """

    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    catalog_class_of = catalog_class_of or {}
    rows = [
        _row_for(v, catalog_class_of.get(v.row.drug_code, ""))
        for v in verdicts
        if v.kind in (VerdictKind.HIT, VerdictKind.UNDECIDABLE)
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(VERDICT_COLUMNS)
        writer.writerows(rows)
    return path
