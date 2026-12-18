"""判定编排（竖切主路径）。

顺序固定：取数 → 分派 → 门控 → 规则判定 → 落产物 + 批次摘要。
任一段失败都显式抛出或记入摘要，不静默改数据、不静默丢行。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..adapters.base import AdapterError
from ..adapters.file_drop import find_sibling_file, load_drug_catalog, load_orders
from ..config import Settings, load_settings
from ..dispatch.gate import apply_gate
from ..dispatch.router import dispatch_rows
from ..models import RowForm, Verdict, VerdictKind
from ..report.verdicts import write_verdicts_csv
from ..rules.limit_rules import check_r1

CATALOG_KEYWORDS = ("药品目录", "catalog")
ROSTER_KEYWORDS = ("处方权", "roster")
TABLE_SUFFIXES = (".xlsx", ".xlsm", ".csv")


@dataclass
class BatchSummary:
    """批次摘要：这一批处理了多少、跳过多少、判了多少。"""

    batch_no: str
    input_rows: int = 0
    dispatched_rows: int = 0
    gated_out_rows: int = 0
    judged_rows: int = 0
    hit_count: int = 0
    clear_count: int = 0
    undecidable_count: int = 0
    density_threshold: float = 0.35
    skipped: list[dict[str, object]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def _batch_no(orders_path: Path) -> str:
    """批次号 = 文件名（不含扩展名）+ 修改日期前 8 位，便于跨天区分。"""

    import datetime as _dt

    stamp = _dt.datetime.fromtimestamp(orders_path.stat().st_mtime).strftime("%Y%m%d")
    return f"{orders_path.stem}-{stamp}"


def _resolve_catalog(orders_path: Path, explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    found = find_sibling_file(orders_path.parent, CATALOG_KEYWORDS, TABLE_SUFFIXES)
    if found is None:
        raise AdapterError(
            "E_UNREADABLE_FILE",
            "未找到院内药品目录",
            detail=(
                f"在 {orders_path.parent} 下按关键词 {CATALOG_KEYWORDS} 找不到目录文件；"
                "请用 --catalog 指定，或把目录表放到提药单同目录"
            ),
        )
    return found


def run_slice(
    orders_path: str | Path,
    out_path: str | Path,
    *,
    catalog_path: str | Path | None = None,
    settings: Settings | None = None,
) -> tuple[BatchSummary, list[Verdict]]:
    """跑一遍最窄判定主路径：真实形态提药单 → 判定表 + 批次摘要。

    返回 (批次摘要, 全部判定条目)。
    """

    settings = settings or load_settings()
    orders_file = Path(orders_path)
    summary = BatchSummary(batch_no=_batch_no(orders_file), density_threshold=settings.density_threshold)

    rows = load_orders(orders_file, remark_max_chars=settings.remark_max_chars)
    summary.input_rows = len(rows)

    catalog_file = _resolve_catalog(orders_file, str(catalog_path) if catalog_path else None)
    catalog = load_drug_catalog(catalog_file)
    summary.notes.append(f"药品目录：{catalog_file.name}，共 {len(catalog)} 条")

    entries = dispatch_rows(rows)
    summary.dispatched_rows = len(entries)

    gate_result = apply_gate(entries, settings.density_threshold)
    summary.gated_out_rows = len(gate_result.skipped)
    summary.skipped = [
        {"行号": s.source_row_no, "形态": s.form.value, "理由": s.reason, "密度": s.density}
        for s in gate_result.skipped
    ]

    verdicts: list[Verdict] = []
    for entry in gate_result.kept:
        if entry.form is not RowForm.DRUG_ORDER:
            continue
        summary.judged_rows += 1
        verdict = check_r1(entry.row, catalog)
        if verdict is None:
            continue
        verdicts.append(verdict)
        if verdict.kind is VerdictKind.HIT:
            summary.hit_count += 1
        elif verdict.kind is VerdictKind.CLEAR:
            summary.clear_count += 1
        else:
            summary.undecidable_count += 1

    write_verdicts_csv(
        verdicts,
        out_path,
        catalog_class_of={code: entry.drug_class for code, entry in catalog.items()},
    )
    summary.notes.append(f"判定表：{Path(out_path)}")
    return summary, verdicts


def write_summary_json(summary: BatchSummary, path: str | Path) -> Path:
    """批次摘要落盘（供界面顶部三个数字与后续审计使用）。"""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(summary.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return target
