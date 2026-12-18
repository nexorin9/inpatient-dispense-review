#!/usr/bin/env python3
"""合成数据生成器：脱敏住院医嘱批次 + 院内心数据名录。

- 零外网依赖：仅标准库 + openpyxl，断网可跑。
- 固定 seed + rows 时输出字节级可复现（xlsx 需归一化 timestamp 保证 sha256 一致）。
- 生成物只进 tests/samples/ 与 tests/stress/，**不写入 tests/gold/**（避免自证循环）。
- 标识一律占位符 <ENCOUNTER-…> / <ORDER-…> / <DRUG-…>，不出现拟真住院号 / 批号 / 效期 / 患者化名。
- --dirty all 逐项可造脏数据矩阵；规模集 1000 行供 T12 门控与 T39 benchmark。
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

# 固定 xlsx 内部时间戳，保证同 seed 两次输出 sha256 一致
FIXED_DT = __import__("datetime").datetime(2026, 1, 1, 0, 0, 0)
RARE_CHAR = "䶮"  # GB18030 可编码，GBK 不可 —— 生僻字四字节区

ORDER_HEADERS = [
    "住院号", "医嘱号", "开立时间", "药品编码", "药品名称", "规格",
    "剂量", "剂量单位", "给药途径", "数量", "数量单位", "天数",
    "用法用量", "医师编码", "病区编码", "频次", "备注",
]
GROUP_HEADERS = [
    ("患者与医嘱标识", 3), ("药品信息", 3), ("用法用量", 6), ("开立与科室", 4), ("备注", 1),
]
LONG_REMARK = "术后镇痛方案调整说明（示例占位文本）：" + "病房护士已按医嘱核对并记录，" * 20 + "尾部标记"

DRUGS = [
    ("<DRUG-101>", "盐酸哌替啶注射液", "2ml:10mg", "麻醉药品", "", False, "v1"),
    ("<DRUG-103>", "盐酸氯胺酮注射液", "2ml:50mg", "第一类精神药品", "", False, "v1"),
    ("<DRUG-201>", "注射用头孢曲松钠", "1g", "抗菌药物", "非限制使用级", False, "v1"),
    ("<DRUG-202>", "注射用头孢吡肟", "2g", "抗菌药物", "限制使用级", False, "v1"),
    ("<DRUG-203>", "注射用美罗培南", "0.5g", "抗菌药物", "特殊使用级", False, "v1"),
    ("<DRUG-401>", "注射用青霉素钠", "80万U", "抗菌药物", "非限制使用级", True, "v1"),
    ("<DRUG-901>", "氯化钠注射液", "100ml", "普通药品", "", False, "v1"),
]

DOCTORS = ["<DOCTOR-01>", "<DOCTOR-02>", "<DOCTOR-03>", "<DOCTOR-04>"]
WARDS = ["<WARD-A01>", "<WARD-A02>", "<WARD-B01>"]


def _stamp(cell):
    cell.number_format = "General"


def _save_deterministic(wb: Workbook, path: Path) -> None:
    """保存 xlsx 并把 docProps/core.xml 的 created/modified 归一为固定值。

    openpyxl 在 save() 内部覆写 modified 为当前 UTC 时间，properties 手工赋值挡不住；
    因此保存后重写 zip 内的 core.xml，保证同 seed 两次运行字节级一致。
    """

    import re
    import zipfile

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    with zipfile.ZipFile(path, "r") as zin:
        items = [(info, zin.read(info.filename)) for info in zin.infolist()]
    fixed_stamp = "2026-01-01T00:00:00Z"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
        for info, data in items:
            # zip entry 的 date_time 由 wb.save() 写入当前时间，跨秒运行会漂移；
            # 一并归一，保证字节级可复现（秒必须为偶数）。
            info.date_time = (2026, 1, 1, 0, 0, 0)
            if info.filename == "docProps/core.xml":
                text = data.decode("utf-8")
                text = re.sub(
                    r"(<dcterms:created\b[^>]*>)[^<]*(</dcterms:created>)",
                    lambda m: m.group(1) + fixed_stamp + m.group(2), text,
                )
                text = re.sub(
                    r"(<dcterms:modified\b[^>]*>)[^<]*(</dcterms:modified>)",
                    lambda m: m.group(1) + fixed_stamp + m.group(2), text,
                )
                data = text.encode("utf-8")
            zout.writestr(info, data)


def _freeze_timestamp(wb: Workbook) -> None:
    """把 workbook 内所有单元格写日期与 core properties 时间固定，保证字节级可复现。

    openpyxl 每次 save 会往 docProps/core.xml 写当前 created/modified 时间戳，
    不固定则同 seed 两次运行的 xlsx sha256 不同（同秒运行恰好相同的假象会骗过校验）。
    """

    wb.properties.created = FIXED_DT
    wb.properties.modified = FIXED_DT
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is not None and hasattr(cell.value, "year"):
                    cell.value = FIXED_DT
        ws.sheet_view.showGridLines = False


def build_orders(path: Path, rows: int, seed: int, dirty: bool) -> None:
    import random

    rng = random.Random(seed)
    wb = Workbook()
    ws = wb.active
    ws.title = "提药单"

    if dirty:
        col = 1
        for title, span in GROUP_HEADERS:
            ws.cell(row=1, column=col, value=title).font = Font(bold=True)
            if span > 1:
                ws.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + span - 1)
            col += span
        header_row = 2
    else:
        header_row = 1

    for idx, head in enumerate(ORDER_HEADERS, start=1):
        ws.cell(row=header_row, column=idx, value=head).font = Font(bold=True)

    def to_full_width(text: str) -> str:
        return "".join(chr(ord(ch) + 0xFEE0) if "0" <= ch <= "9" else ch for ch in text)

    r = header_row + 1
    for i in range(1, rows + 1):
        code, name, spec, dclass, level, skin, ver = DRUGS[i % len(DRUGS)]
        qty = str(rng.randint(1, 3))
        days = str(rng.randint(1, 5))
        remark = "示例占位说明"
        if dirty and i % 17 == 0:
            qty, days = to_full_width(qty), to_full_width(days)
        if dirty and i % 13 == 0:
            remark = LONG_REMARK
        if dirty and i % 11 == 0:
            remark = f"术后镇痛 个体化备注含生僻字 {RARE_CHAR} {i}（示例占位）"
        if dirty and i % 19 == 0:
            # 空行脏行：整行留空
            r += 1
            continue
        if dirty and i % 23 == 0:
            # 重复表头行
            for idx, head in enumerate(ORDER_HEADERS, start=1):
                ws.cell(row=r, column=idx, value=head)
            r += 1
            continue
        if dirty and i % 29 == 0:
            # 药品码 0 命中
            code = f"<DRUG-{900 + i}>"
        values = [
            f"<ENCOUNTER-{i:05d}>", f"<ORDER-{i:05d}>", f"2026-11-{21 + (i % 7):02d} 07:{i % 60:02d}",
            code, name, spec, "10", "mg", "静脉注射", qty, "支", days,
            f"静脉注射 10mg qd", rng.choice(DOCTORS), rng.choice(WARDS), "qd", remark,
        ]
        for idx, value in enumerate(values, start=1):
            cell = ws.cell(row=r, column=idx, value=value)
            _stamp(cell)
        r += 1

    _freeze_timestamp(wb)
    path.parent.mkdir(parents=True, exist_ok=True)
    _save_deterministic(wb, path)


def build_catalog(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "药品目录"
    ws.append(["药品编码", "药品名称", "规格", "药品类别", "抗菌药物分级", "需皮试", "目录版本"])
    for code, name, spec, dclass, level, skin, ver in DRUGS:
        ws.append([code, name, spec, dclass, level, "是" if skin else "否", ver])
    _freeze_timestamp(wb)
    path.parent.mkdir(parents=True, exist_ok=True)
    _save_deterministic(wb, path)


def build_roster(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "处方权名录"
    ws.append(["医师编码", "处方权范围", "生效日期", "失效日期"])
    scopes = ["麻醉药品处方权", "抗菌药物处方权", "普通处方权", "麻醉药品处方权"]
    for doc, scope in zip(DOCTORS, scopes):
        ws.append([doc, scope, "2026-01-01", "2027-12-31"])
    _freeze_timestamp(wb)
    path.parent.mkdir(parents=True, exist_ok=True)
    _save_deterministic(wb, path)


def build_auth(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "科室抗菌药物授权"
    ws.append(["病区编码", "抗菌药物分级", "授权版本"])
    for ward in WARDS:
        for level in ("非限制使用级", "限制使用级", "特殊使用级"):
            ws.append([ward, level, "v1"])
    _freeze_timestamp(wb)
    path.parent.mkdir(parents=True, exist_ok=True)
    _save_deterministic(wb, path)


def build_skin_test(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "皮试清单"
    ws.append(["药品编码", "试验类型", "清单版本"])
    ws.append(["<DRUG-401>", "青霉素皮试", "v1"])
    _freeze_timestamp(wb)
    path.parent.mkdir(parents=True, exist_ok=True)
    _save_deterministic(wb, path)


def dirty_marker(path: Path, rows: int, seed: int) -> None:
    """脏行标记文件：记录本次造了哪些脏形态，可回溯。"""
    import json

    payload = {
        "seed": seed,
        "rows": rows,
        "matrix": ["GB18030 生僻字", "合并表头", "多表头", "空行脏行", "全角数字",
                   "超长备注截断", "缺列", "同医嘱号不同住院号（由单测构造）",
                   "药品码 0 命中", "药品码多命中（由单测构造）"],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256_dir(directory: Path) -> str:
    """对目录内所有 xlsx / json 按文件名排序做哈希，用于可复现校验。"""
    h = hashlib.sha256()
    for p in sorted(directory.iterdir()):
        if p.is_file() and p.suffix.lower() in (".xlsx", ".json"):
            h.update(p.name.encode("utf-8"))
            h.update(p.read_bytes())
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description="合成脱敏住院医嘱批次与院内名录（断网可跑）")
    ap.add_argument("--seed", type=int, default=20261121, help="随机种子，固定则输出可复现")
    ap.add_argument("--rows", type=int, default=1000, help="当批医嘱行数")
    ap.add_argument("--dirty", choices=("none", "all"), default="all", help="是否造脏数据矩阵")
    ap.add_argument("--out-dir", required=True, help="输出目录（只应指向 tests/stress/ 或 tests/samples/）")
    args = ap.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    build_orders(out / "当批住院医嘱_合成.xlsx", args.rows, args.seed, args.dirty == "all")
    build_catalog(out / "院内药品目录_合成.xlsx")
    build_roster(out / "处方权名录_合成.xlsx")
    build_auth(out / "科室抗菌药物授权_合成.xlsx")
    build_skin_test(out / "皮试清单_合成.xlsx")
    dirty_marker(out / "dirty-matrix.json", args.rows, args.seed)
    print(f"合成完成：{out}（seed={args.seed}, rows={args.rows}, dirty={args.dirty}）")
    print(f"目录 sha256：{sha256_dir(out)}")


if __name__ == "__main__":
    main()
