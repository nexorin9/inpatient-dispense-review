"""结构化日志与批次摘要记账（载荷不落日志 · 摘要字段齐全）。

每条日志记录 batch_no / 级别 / 阶段 / 行号 / 字段名 / 错误码；只记行号与字段名，
不记药名、住院号、身份证、诊断全文。
批次摘要 JSON：输入行数 / 分派行数 / 门控跳过行数 / 受保护行数 / 判定条目数 /
不可判定数 / 待裁定数 / 取回次数 / 写回成功数 / 写回失败数 / 一致率 / 耗时。
单步失败记 skip 并继续管线，不中断批次。
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path


SUMMARY_FIELDS = (
    "batch_no", "input_rows", "dispatched_rows", "gated_out_rows", "protected_rows",
    "verdict_rows", "undecidable_rows", "deferred_rows", "retrieval_count",
    "writeback_ok", "writeback_failed", "agreement", "elapsed_ms",
)


@dataclass
class BatchSummaryFull:
    batch_no: str = ""
    input_rows: int = 0
    dispatched_rows: int = 0
    gated_out_rows: int = 0
    protected_rows: int = 0
    verdict_rows: int = 0
    undecidable_rows: int = 0
    deferred_rows: int = 0
    retrieval_count: int = 0
    writeback_ok: int = 0
    writeback_failed: int = 0
    agreement: float | None = None
    elapsed_ms: int = 0
    steps: list[dict[str, object]] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return asdict(self)

    def assert_complete(self) -> None:
        d = self.as_dict()
        missing = [f for f in SUMMARY_FIELDS if f not in d]
        if missing:
            raise ValueError(f"批次摘要缺字段：{missing}")


class StructuredLogger:
    """结构化日志 + 批次摘要落盘。"""

    def __init__(self, batch_no: str, log_path: str | Path | None = None) -> None:
        self.batch_no = batch_no
        self.log_path = Path(log_path) if log_path else None
        self.lines: list[str] = []
        self.summary = BatchSummaryFull(batch_no=batch_no)
        self.started = time.time()

    def event(self, *, level: str, stage: str, source_row_no: int = 0,
              field_name: str = "", error_code: str = "") -> None:
        """只记行号 / 字段名 / 错误码，绝不记载荷。"""

        line = json.dumps({
            "batch_no": self.batch_no, "level": level, "stage": stage,
            "source_row_no": source_row_no, "field_name": field_name, "error_code": error_code,
        }, ensure_ascii=False)
        self.lines.append(line)

    def skip(self, *, stage: str, source_row_no: int, reason_code: str) -> None:
        """单步失败记 skip 并继续管线。"""

        self.event(level="SKIP", stage=stage, source_row_no=source_row_no, error_code=reason_code)

    def finish(self, *, summary_path: str | Path | None = None) -> dict[str, object]:
        self.summary.elapsed_ms = int((time.time() - self.started) * 1000)
        self.summary.assert_complete()
        if summary_path:
            p = Path(summary_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(self.summary.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self.log_path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")
        return self.summary.as_dict()

    def assert_no_payload(self) -> None:
        joined = "\n".join(self.lines)
        for token in ("盐酸", "注射液", "<ENCOUNTER-", "<DRUG-", "诊断", "患者姓名"):
            assert token not in joined, f"日志出现载荷字段：{token}"
