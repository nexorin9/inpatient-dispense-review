"""取数一致性校验：同一份样例走 T1 / T2 / T3 产出逐字段相等的同一内部结构。

三种形态取到的同一批医嘱必须完全一致，否则后面的判定就没有可核对的口径。
字段相等判定包含脏字段归一后的值（日期格式、全角数字、编码），差异字段逐条列出。
T4 人工台账是独立一条路径（心数据而非医嘱），单独做心数据一致性校验，与前三路解耦。
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

import httpx
from openpyxl import Workbook

from ..models import MedOrderRow
from .base import MedOrderSource
from .file_drop import load_orders
from .his_api import HisApiSource
from .sql_view import SqlViewSource

# 对比时排除行级锚点差异（三路行号来源不同），只比业务字段
COMPARE_FIELDS = tuple(f for f in MedOrderRow.__dataclass_fields__ if f not in ("source_row_no", "raw_row", "notes"))


def diff_rows(a: MedOrderRow, b: MedOrderRow) -> list[str]:
    da, db = asdict(a), asdict(b)
    return [f for f in COMPARE_FIELDS if da[f] != db[f]]


def sample_canonical_rows() -> list[dict[str, object]]:
    """一份干净子集（由 T5 风格的占位标识构造，三路共用）。"""

    return [{
        "encounter_no": "<ENC-001>", "order_no": "<ORD-001>", "drug_code": "<DRUG-101>",
        "drug_name": "盐酸哌替啶注射液", "spec": "2ml:10mg", "dose": "10", "dose_unit": "mg",
        "route": "静脉注射", "qty": "1", "qty_unit": "支", "days": "1", "freq_code": "qd",
        "usage_text": "静脉注射 10mg qd", "order_time": "2026-11-21 07:10",
        "doctor_code": "<DOC-01>", "ward_code": "<WARD-A01>", "remark": "示例占位",
    }]


def via_sql(sample: list[dict]) -> list[MedOrderRow]:
    """T1：Oracle 视图返回大写列名（字段映射把列名归一到内部结构）。"""

    upper = []
    column_by_field = {
        "encounter_no": "ENCOUNTER_NO", "order_no": "ORDER_NO", "drug_code": "DRUG_CODE",
        "drug_name": "DRUG_NAME", "spec": "SPEC", "dose": "DOSE", "dose_unit": "DOSE_UNIT",
        "route": "ROUTE", "qty": "QTY", "qty_unit": "QTY_UNIT", "days": "DAYS",
        "freq_code": "FREQ_CODE", "usage_text": "USAGE_TEXT", "order_time": "ORDER_TIME",
        "doctor_code": "DOCTOR_CODE", "ward_code": "WARD_CODE", "remark": "REMARK",
    }
    for row in sample:
        upper.append({column_by_field[f]: v for f, v in row.items()})
    field_map = {f: c for f, c in column_by_field.items()}
    source = SqlViewSource(execute=lambda _sql: upper, field_map=field_map)
    return source.fetch_orders("B-CONF")


def via_file(sample: list[dict], path: str | Path) -> list[MedOrderRow]:
    """T2：HIS 导出 xlsx（列名与 aliases 对齐）。"""

    headers = ["住院号", "医嘱号", "药品编码", "药品名称", "规格", "剂量", "剂量单位",
               "给药途径", "数量", "数量单位", "天数", "频次", "用法用量",
               "开立时间", "医师编码", "病区编码", "备注"]
    keys = ["encounter_no", "order_no", "drug_code", "drug_name", "spec", "dose", "dose_unit",
            "route", "qty", "qty_unit", "days", "freq_code", "usage_text",
            "order_time", "doctor_code", "ward_code", "remark"]
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for row in sample:
        ws.append([row[k] for k in keys])
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    wb.save(target)
    return load_orders(target)


def via_api(sample: list[dict]) -> list[MedOrderRow]:
    """T3：正式接口 JSON（蛇形字段名）。"""

    payload = {"data": {"total": len(sample), "orders": sample}}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    src = HisApiSource(base_url="http://his.test", his_token="x", transport=httpx.MockTransport(handler))
    return src.fetch_orders("B-CONF")


def check_conformance(sample: list[dict] | None = None, *, xlsx_path: str | Path = "/tmp/np-conformance.xlsx") -> dict[str, object]:
    """三路逐字段比对；返回差异清单（为空表示一致）。"""

    sample = sample if sample is not None else sample_canonical_rows()
    rows = {"T1_sql": via_sql(sample), "T2_file": via_file(sample, xlsx_path), "T3_api": via_api(sample)}
    reports: dict[str, object] = {}
    base_key = "T1_sql"
    for name, got in rows.items():
        if name == base_key:
            continue
        diffs: list[str] = []
        if len(got) != len(rows[base_key]):
            diffs.append(f"行数不等：{len(got)} vs {len(rows[base_key])}")
        else:
            for idx, (a, b) in enumerate(zip(got, rows[base_key]), start=1):
                for field in diff_rows(a, b):
                    diffs.append(f"第{idx}行 {field}: {getattr(a, field)!r} vs {getattr(b, field)!r}")
        reports[name] = diffs
    return {"passed": all(not d for d in reports.values()), "differences": reports}


def check_manual_roster_conformance(roster_path: str | Path, *, doctor_code: str) -> dict[str, object]:
    """T4 独立路径：心数据一致性（查不到即不可判定，不与前三路混合）。"""

    from .manual_roster import ManualRoster

    m = ManualRoster(roster_path)
    entry = m.lookup_prescriber(doctor_code)
    return {"path": "T4_manual_roster", "found": entry is not None,
            "scope": entry.authority_scope if entry else "不可判定（查不到，不默认合规）",
            "version": m.version, "conflicts": m.conflicts}
