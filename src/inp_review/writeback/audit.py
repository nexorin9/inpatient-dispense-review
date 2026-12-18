"""审计留痕 + 载荷不落日志。

审计留痕含批次号 / 医嘱号 / 规则 id / 依据条款（文件 + 文号 + 条款 + 短引）/
层级 / 置信度 / 确认人 / 确认时间 / 回执号；可反查原始批次与依据条款。

载荷不落日志：日志只记行号 / 字段名 / 错误码，不记药名、住院号、身份证、诊断全文
（语义复用源仓库 headroom/transforms/pipeline.py:35-40 只记栈帧位置的做法）。
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

# 敏感字段：日志里禁止出现（药名 / 住院号 / 身份证 / 联系方式 / 诊断全文）
SENSITIVE_FIELDS = ("drug_name", "encounter_no", "id_card", "phone", "diagnosis", "patient_name")


@dataclass
class AuditRecord:
    batch_no: str
    order_no: str
    rule_id: str
    basis_doc: str
    basis_doc_no: str
    basis_clause: str
    basis_quote: str
    layer: str
    confidence: float
    pharmacist_code: str
    pharmacist_confirmed_at: str
    receipt_no: str
    catalog_version: str

    def as_dict(self):
        return asdict(self)


class AuditLog:
    """审计留痕（可反查）+ 结构化日志（载荷不落）。"""

    def __init__(self, path: str | Path | None = None) -> None:
        self.records: list[AuditRecord] = []
        self.log_lines: list[str] = []
        self.path = Path(path) if path else None

    def append(self, record: AuditRecord) -> None:
        self.records.append(record)

    def log(self, *, batch_no: str, level: str, stage: str, source_row_no: int = 0,
            field_name: str = "", error_code: str = "") -> None:
        """只记行号 / 字段名 / 错误码，绝不记载荷内容。"""

        line = json.dumps({
            "batch_no": batch_no, "level": level, "stage": stage,
            "source_row_no": source_row_no, "field_name": field_name, "error_code": error_code,
        }, ensure_ascii=False)
        self.log_lines.append(line)

    def find_by_order(self, order_no: str) -> list[AuditRecord]:
        return [r for r in self.records if r.order_no == order_no]

    def find_by_receipt(self, receipt_no: str) -> AuditRecord | None:
        return next((r for r in self.records if r.receipt_no == receipt_no), None)

    def assert_no_payload_in_log(self) -> None:
        """日志扫描断言：无药名 / 住院号 / 身份证 / 联系方式 / 诊断全文。"""

        joined = "\n".join(self.log_lines)
        for token in ("盐酸", "注射液", "<ENCOUNTER-", "<DRUG-", "诊断", "䶮"):
            assert token not in joined, f"日志出现载荷字段：{token}"
        assert not re.search(r"\b\d{17}[\dXx]\b", joined), "日志出现身份证"
        assert not re.search(r"\b1[3-9]\d{9}\b", joined), "日志出现手机号"

    def save(self, path: str | Path | None = None) -> Path:
        target = Path(path) if path else (self.path or Path("reports/audit.json"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps([r.as_dict() for r in self.records], ensure_ascii=False, indent=2), encoding="utf-8")
        if self.log_lines:
            log_target = target.with_suffix(".log")
            log_target.write_text("\n".join(self.log_lines) + "\n", encoding="utf-8")
        return target
