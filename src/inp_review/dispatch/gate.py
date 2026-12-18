"""门控：判定信息密度不过阈值 → 整段跳过（不解析、不入库、不留检索标记）。

约定：**密度恰好等于阈值即跳过**（score <= threshold 判跳过）。
跳过必须留痕：行号 + 理由可回溯，但不得被当成「今天没医嘱」。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..models import RowForm
from .density import estimate_density
from .router import DispatchEntry

EMPTY_ROW_REASON = "空行"
REPEAT_HEADER_REASON = "重复表头行"


@dataclass
class SkippedRow:
    """被门控跳过的一行：行号 + 理由 + 形态。"""

    source_row_no: int
    form: RowForm
    reason: str
    density: float


@dataclass
class GateResult:
    kept: list[DispatchEntry]
    skipped: list[SkippedRow]

    @property
    def total(self) -> int:
        return len(self.kept) + len(self.skipped)


def apply_gate(entries: list[DispatchEntry], threshold: float) -> GateResult:
    """按密度门控过滤分派结果。"""

    kept: list[DispatchEntry] = []
    skipped: list[SkippedRow] = []
    for entry in entries:
        notes = entry.row.notes or []
        if EMPTY_ROW_REASON in notes:
            skipped.append(SkippedRow(entry.row.source_row_no, entry.form, EMPTY_ROW_REASON, 0.0))
            continue
        if REPEAT_HEADER_REASON in notes:
            skipped.append(SkippedRow(entry.row.source_row_no, entry.form, REPEAT_HEADER_REASON, 0.0))
            continue
        density = estimate_density(entry.row)
        if density.score <= threshold:
            skipped.append(
                SkippedRow(
                    entry.row.source_row_no,
                    entry.form,
                    f"判定信息密度 {density.score:.2f} ≤ 阈值 {threshold:.2f}（{density.band}）",
                    density.score,
                )
            )
            continue
        kept.append(entry)
    return GateResult(kept=kept, skipped=skipped)
