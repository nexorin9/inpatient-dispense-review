"""导出《发药前待确认清单》xlsx（可交科的产物：条目 + 依据条款 + 原文行号 + 确认状态）。

必须能对着原始医嘱逐条核对，不能只有结论没有出处。
导出前做隐私检查：只落住院号 + 医嘱号 + 院内药品码，不落姓名/身份证/联系方式/诊断全文。
导出内容与界面所见一致（同一数据源），并含导出时间与目录版本。
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from openpyxl import Workbook

from ..models import Verdict

EXPORT_COLUMNS = [
    "序号", "住院号", "医嘱号", "药品与规格", "剂量与途径", "触发规则",
    "依据条款（文件+文号+条款）", "依据短引", "原始行号", "判定层级",
    "置信度", "确认状态", "回执号",
]

# 隐私检查：这些字段出现在任一单元格即拒绝导出
FORBIDDEN_TOKENS = ("身份证", "联系电话", "患者姓名", "临床诊断全文")
IMPORT_CHAR_MIN = 15  # 身份证 18 位；低于此长度的数值串不是身份证


class PrivacyCheckError(Exception):
    """隐私检查未通过，拒绝导出并说明原因。"""


def check_privacy(rows: list[list[object]]) -> None:
    """导出前隐私检查：不落姓名/身份证/联系方式/诊断全文。"""

    for r_idx, row in enumerate(rows, start=1):
        for c_idx, cell in enumerate(row, start=1):
            text = str(cell or "")
            if any(token in text for token in FORBIDDEN_TOKENS):
                raise PrivacyCheckError(f"第 {r_idx} 行第 {c_idx} 列含禁止落盘字段，拒绝导出")
            # 18 位身份证号（纯数字末位可为 X）
            import re
            if re.fullmatch(r"\d{17}[\dXx]", text):
                raise PrivacyCheckError(f"第 {r_idx} 行第 {c_idx} 列疑似身份证号，拒绝导出")
            if re.fullmatch(r"1[3-9]\d{9}", text):
                raise PrivacyCheckError(f"第 {r_idx} 行第 {c_idx} 列疑似手机号，拒绝导出")


def build_rows(verdicts: list[Verdict], *, state_of=None, receipt_of=None) -> list[list[object]]:
    """把判定条目转成导出行（同一数据源，界面所见即所得）。"""

    rows: list[list[object]] = []
    for idx, v in enumerate(verdicts, start=1):
        row = v.row
        state = state_of((v.order_no, v.rule_id)) if state_of else "待确认"
        receipt = receipt_of((v.order_no, v.rule_id)) if receipt_of else ""
        rows.append([
            idx, row.encounter_no, row.order_no, f"{row.drug_name} {row.spec}".strip(),
            f"{row.dose}{row.dose_unit} / {row.route}".strip(" /"), v.rule_id,
            v.basis.citation, v.basis.quote, row.source_row_no, v.layer.value,
            "", state, receipt,
        ])
    return rows


def export_xlsx(
    verdicts: list[Verdict], out_path: str | Path, *, catalog_version: str = "",
    state_of=None, receipt_of=None, exported_at: str | None = None,
) -> Path:
    """导出 xlsx；隐私检查不过则拒绝（不生成半成品文件）。"""

    rows = build_rows(verdicts, state_of=state_of, receipt_of=receipt_of)
    check_privacy(rows)
    stamp = exported_at or dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    wb = Workbook()
    ws = wb.active
    ws.title = "发药前待确认清单"
    ws.append(["发药前待确认清单", f"导出时间：{stamp}", f"目录版本：{catalog_version}"])
    ws.append(EXPORT_COLUMNS)
    for row in rows:
        ws.append(row)
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    wb.save(target)
    return target
