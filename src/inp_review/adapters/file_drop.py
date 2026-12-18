"""T2 文件投递适配器：HIS 导出提药单 xlsx / csv。

现场坑集中在编码与表头：合并表头、多表头、空行脏行、全角数字、超长备注截断。
本模块只做「读进来 → 同一内部结构」，判定留给规则层。
"""

from __future__ import annotations

import csv
import io
import unicodedata
from pathlib import Path

from openpyxl import load_workbook

from ..models import DrugCatalog, MedOrderRow, PrescriberAuthority
from .base import AdapterError, ErrorCode

# 字段别名：不同院 HIS 导出列名不一致，按别名映射到内部字段
ORDER_ALIASES: dict[str, tuple[str, ...]] = {
    "encounter_no": ("住院号", "住院流水号", "病案号", "住院病案号"),
    "order_no": ("医嘱号", "医嘱编号", "医嘱id", "医嘱id号"),
    "order_time": ("开立时间", "开嘱时间", "医嘱时间", "开立日期"),
    "drug_code": ("药品编码", "药品代码", "院内药品编码", "药品id"),
    "drug_name": ("药品名称", "通用名", "药品名"),
    "spec": ("规格", "药品规格"),
    "dose": ("剂量", "单次剂量"),
    "dose_unit": ("剂量单位",),
    "route": ("给药途径", "途径", "给药方式"),
    "qty": ("数量", "发药数量", "数量合计"),
    "qty_unit": ("数量单位",),
    "days": ("天数", "用药天数", "处方天数"),
    "freq_code": ("频次", "给药频次", "qdqd"),
    "usage_text": ("用法用量", "用法", "用法说明"),
    "doctor_code": ("医师编码", "开嘱医师编码", "医生编码", "工号"),
    "ward_code": ("病区编码", "科室编码", "病区", "科室"),
    "remark": ("备注", "医嘱备注", "说明"),
}

CATALOG_ALIASES: dict[str, tuple[str, ...]] = {
    "drug_code": ("药品编码", "药品代码", "院内药品编码"),
    "drug_name": ("药品名称", "通用名"),
    "spec": ("规格",),
    "drug_class": ("药品类别", "管制类别", "特殊管理类别"),
    "antibiotic_level": ("抗菌药物分级", "分级"),
    "skin_test_required": ("需皮试", "皮试", "需做过敏试验"),
    "catalog_version": ("目录版本", "版本"),
}

ROSTER_ALIASES: dict[str, tuple[str, ...]] = {
    "doctor_code": ("医师编码", "医生编码", "工号"),
    "authority_scope": ("处方权范围", "权限范围", "授权范围"),
    "valid_from": ("生效日期", "有效期起", "起始日期"),
    "valid_to": ("失效日期", "有效期止", "截止日期"),
}

REQUIRED_ORDER_COLUMNS = ("encounter_no", "order_no", "drug_code")


def _norm_header(value: object) -> str:
    """表头归一：去空白 + 全角转半角。"""

    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).strip()
    return text.replace(" ", "")


def _cell_text(value: object) -> str:
    """单元格文本归一：None → 空串；全角数字/字母转半角。"""

    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return unicodedata.normalize("NFKC", str(value)).strip()


def _map_header(header_cells: list[object], aliases: dict[str, tuple[str, ...]]) -> dict[str, int]:
    """把一行表头映射成 {内部字段: 列下标}。"""

    normalized = [_norm_header(c) for c in header_cells]
    mapping: dict[str, int] = {}
    for field_name, candidates in aliases.items():
        for idx, head in enumerate(normalized):
            if head and head in candidates:
                mapping[field_name] = idx
                break
    return mapping


def _find_header_row(rows: list[list[object]], aliases: dict[str, tuple[str, ...]],
                     required: tuple[str, ...], scan: int = 8) -> tuple[int, dict[str, int]]:
    """在前若干行里找出真正的表头行（合并表头 / 多表头）。

    找不到就显式报错并列出期望列名与实际列名，不静默填默认值。
    """

    best: tuple[int, dict[str, int]] | None = None
    best_hit = -1
    for idx, cells in enumerate(rows[:scan]):
        mapping = _map_header(cells, aliases)
        if not mapping:
            continue
        hit = sum(1 for field_name in required if field_name in mapping)
        if hit > best_hit:
            best_hit = hit
            best = (idx, mapping)
        if hit == len(required):
            return idx, mapping
    if best is None:
        actual = [c for c in (rows[0] if rows else []) if c is not None]
        raise AdapterError(
            ErrorCode.MISSING_COLUMN,
            "未能在表头前若干行找到医嘱列",
            detail=f"期望列（任一别名）：{required}；实际首行列名：{actual}",
        )
    return best


def _read_xlsx_rows(path: Path) -> list[list[object]]:
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - 统一转成可区分错误码
        raise AdapterError(ErrorCode.UNREADABLE_FILE, f"无法读取工作簿：{path.name}", detail=str(exc)) from exc
    try:
        ws = wb[wb.sheetnames[0]]
        return [list(row) for row in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def _read_csv_rows(path: Path) -> list[list[object]]:
    raw = path.read_bytes()
    text = None
    for encoding in ("utf-8-sig", "gb18030", "gbk"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise AdapterError(
            ErrorCode.BAD_ENCODING,
            f"无法解码 CSV：{path.name}",
            detail="候选编码：utf-8-sig / gb18030 / gbk 均失败；请另存为 xlsx 或确认编码",
        )
    return [row for row in csv.reader(io.StringIO(text))]


def _rows_from_path(path: Path) -> list[list[object]]:
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        return _read_xlsx_rows(path)
    if suffix in (".csv", ".txt"):
        return _read_csv_rows(path)
    raise AdapterError(
        ErrorCode.UNREADABLE_FILE,
        f"不支持的文件类型：{suffix}",
        detail="本轮支持 .xlsx / .xlsm / .csv",
    )


def _truncate_remark(value: str, limit: int, notes: list[str]) -> str:
    if len(value) <= limit:
        return value
    notes.append(f"备注截断（原长 {len(value)} 字符，保留前 {limit}）")
    return value[:limit] + "…"


def load_orders(path: str | Path, *, remark_max_chars: int = 200) -> list[MedOrderRow]:
    """读一份 HIS 导出提药单 → 统一内部结构 MedOrderRow 列表。

    脏行（空行、缺列、重复表头）不静默丢弃：留在 rows 里并带 notes，
    由分派与门控决定跳过与否，跳过理由进批次摘要。
    """

    file_path = Path(path)
    if not file_path.exists():
        raise AdapterError(ErrorCode.UNREADABLE_FILE, f"提药单不存在：{file_path}")
    rows = _rows_from_path(file_path)
    header_idx, mapping = _find_header_row(rows, ORDER_ALIASES, REQUIRED_ORDER_COLUMNS)
    missing = [f for f in REQUIRED_ORDER_COLUMNS if f not in mapping]
    if missing:
        actual = [c for c in (rows[header_idx] if header_idx < len(rows) else []) if c is not None]
        raise AdapterError(
            ErrorCode.MISSING_COLUMN,
            "提药单缺少必需列",
            detail=f"缺失字段：{missing}；实际表头：{actual}",
        )

    out: list[MedOrderRow] = []
    seen: dict[str, str] = {}
    for offset, cells in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        values = {f: (_cell_text(cells[i]) if i < len(cells) else "") for f, i in mapping.items()}
        raw_row = "|".join(_cell_text(c) for c in cells if _cell_text(c) != "")
        notes: list[str] = []
        if raw_row == "":
            notes.append("空行")
        elif values.get("drug_name") in ("药品名称",) and values.get("drug_code") in ("药品编码",):
            notes.append("重复表头行")

        remark = _truncate_remark(values.get("remark", ""), remark_max_chars, notes)
        row = MedOrderRow(
            encounter_no=values.get("encounter_no", ""),
            order_no=values.get("order_no", ""),
            drug_code=values.get("drug_code", ""),
            drug_name=values.get("drug_name", ""),
            spec=values.get("spec", ""),
            dose=values.get("dose", ""),
            dose_unit=values.get("dose_unit", ""),
            route=values.get("route", ""),
            qty=values.get("qty", ""),
            qty_unit=values.get("qty_unit", ""),
            days=values.get("days", ""),
            freq_code=values.get("freq_code", ""),
            usage_text=values.get("usage_text", ""),
            order_time=values.get("order_time", ""),
            doctor_code=values.get("doctor_code", ""),
            ward_code=values.get("ward_code", ""),
            remark=remark,
            source_row_no=offset,
            raw_row=raw_row,
            notes=notes,
        )
        if row.order_no:
            previous = seen.get(row.order_no)
            if previous is not None and previous != row.encounter_no:
                raise AdapterError(
                    ErrorCode.ENTITY_BINDING,
                    "实体绑定失败：同一医嘱号对应不同住院号",
                    detail=f"医嘱号 {row.order_no}，行号 {row.source_row_no}",
                )
            seen[row.order_no] = row.encounter_no
        out.append(row)
    if not out:
        raise AdapterError(ErrorCode.EMPTY_BATCH, f"提药单没有数据行：{file_path.name}")
    return out


def load_drug_catalog(path: str | Path) -> dict[str, DrugCatalog]:
    """读院内药品目录 xlsx → {药品码: DrugCatalog}。"""

    file_path = Path(path)
    if not file_path.exists():
        raise AdapterError(ErrorCode.UNREADABLE_FILE, f"药品目录不存在：{file_path}")
    rows = _rows_from_path(file_path)
    header_idx, mapping = _find_header_row(rows, CATALOG_ALIASES, ("drug_code",))
    catalog: dict[str, DrugCatalog] = {}
    for cells in rows[header_idx + 1:]:
        values = {f: (_cell_text(cells[i]) if i < len(cells) else "") for f, i in mapping.items()}
        code = values.get("drug_code", "")
        if not code:
            continue
        catalog[code] = DrugCatalog(
            drug_code=code,
            drug_name=values.get("drug_name", ""),
            spec=values.get("spec", ""),
            drug_class=values.get("drug_class", ""),
            antibiotic_level=values.get("antibiotic_level", ""),
            skin_test_required=values.get("skin_test_required", "") in ("是", "Y", "y", "1", "True"),
            catalog_version=values.get("catalog_version", ""),
        )
    return catalog


def load_prescriber_roster(path: str | Path) -> dict[str, PrescriberAuthority]:
    """读处方权名录 xlsx → {医师编码: PrescriberAuthority}。"""

    file_path = Path(path)
    if not file_path.exists():
        raise AdapterError(ErrorCode.UNREADABLE_FILE, f"处方权名录不存在：{file_path}")
    rows = _rows_from_path(file_path)
    header_idx, mapping = _find_header_row(rows, ROSTER_ALIASES, ("doctor_code",))
    roster: dict[str, PrescriberAuthority] = {}
    for cells in rows[header_idx + 1:]:
        values = {f: (_cell_text(cells[i]) if i < len(cells) else "") for f, i in mapping.items()}
        code = values.get("doctor_code", "")
        if not code:
            continue
        roster[code] = PrescriberAuthority(
            doctor_code=code,
            authority_scope=values.get("authority_scope", ""),
            valid_from=values.get("valid_from", ""),
            valid_to=values.get("valid_to", ""),
        )
    return roster


def find_sibling_file(directory: Path, keywords: tuple[str, ...], suffixes: tuple[str, ...]) -> Path | None:
    """在同目录里按关键词找一个文件（提药单旁边的药品目录 / 名录）。"""

    for path in sorted(directory.iterdir()):
        if path.is_file() and path.suffix.lower() in suffixes and any(k in path.name for k in keywords):
            return path
    return None
