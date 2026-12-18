#!/usr/bin/env python3
"""生成 tests/samples/ 下的脱敏样例数据（提药单 / 药品目录 / 处方权名录）。

样例刻意保留现场脏数据：合并表头、重复表头、空行、全角数字、缺列、
超长备注截断、GB18030 生僻字、目录未命中。

标识一律用占位符（<ENCOUNTER-0001> / <ORDER-0001> / <DRUG-101>），
不出现拟真住院号、批号、效期或患者化名。
"""

from __future__ import annotations

import argparse
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

# 生僻字：GB18030 可编码，GBK 不可编码 —— 导出为 GB18030 时不丢字，换 GBK 会变问号
RARE_CHAR = "䶮"

ORDER_HEADERS = [
    "住院号", "医嘱号", "开立时间", "药品编码", "药品名称", "规格",
    "剂量", "剂量单位", "给药途径", "数量", "数量单位", "天数",
    "用法用量", "医师编码", "病区编码", "频次", "备注",
]

GROUP_HEADERS = [
    ("患者与医嘱标识", 3),
    ("药品信息", 3),
    ("用法用量", 6),
    ("开立与科室", 4),
    ("备注", 1),
]

LONG_REMARK = (
    "术后镇痛方案调整说明（示例占位文本）："
    + "病房护士已按医嘱核对并记录，" * 20
    + "尾部"
)


def build_orders(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "提药单"

    # 第 1 行：合并分组表头（模拟 HIS 导出的两级表头）
    col = 1
    for title, span in GROUP_HEADERS:
        ws.cell(row=1, column=col, value=title).font = Font(bold=True)
        if span > 1:
            ws.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + span - 1)
        col += span
    ws.cell(row=1, column=1).alignment = Alignment(horizontal="center")

    # 第 2 行：真实列名
    for idx, head in enumerate(ORDER_HEADERS, start=1):
        ws.cell(row=2, column=idx, value=head).font = Font(bold=True)

    rows: list[list[object]] = [
        # 命中 R1：麻醉药品住院逐日开具，却一次给 3 天 3 支
        ["<ENCOUNTER-0001>", "<ORDER-0001>", "2026-11-21 07:10", "<DRUG-101>",
         "盐酸哌替啶注射液", "2ml:10mg", "20", "mg", "静脉注射", "3", "支", "3",
         "静脉注射 20mg", "<DOCTOR-01>", "<WARD-A01>", "qd", "术后镇痛（示例占位）"],
        # 合规：麻醉药品 1 日常量逐日开具 → 不拦截
        ["<ENCOUNTER-0001>", "<ORDER-0002>", "2026-11-21 07:12", "<DRUG-102>",
         "吗啡注射液", "1ml:10mg", "10", "mg", "静脉注射", "1", "支", "1",
         "静脉注射 10mg", "<DOCTOR-01>", "<WARD-A01>", "qd", "癌性疼痛（示例占位）"],
        # 普通药品 → 不适用 R1
        ["<ENCOUNTER-0002>", "<ORDER-0003>", "2026-11-21 08:02", "<DRUG-201>",
         "注射用头孢曲松钠", "1g", "1", "g", "静脉滴注", "2", "支", "2",
         "静脉滴注 1g", "<DOCTOR-02>", "<WARD-A02>", "qd", "围术期预防用药（示例占位）"],
        # 目录未命中 → 不可判定（绝不默认合规）
        ["<ENCOUNTER-0002>", "<ORDER-0004>", "2026-11-21 08:05", "<DRUG-999>",
         "院内目录未收录药品（示例占位）", "1ml", "1", "ml", "静脉注射", "1", "支", "1",
         "静脉注射", "<DOCTOR-02>", "<WARD-A02>", "qd", "目录未收录（示例占位）"],
        # 全角数字 + 精一药品超量 → 命中 R1
        ["<ENCOUNTER-0003>", "<ORDER-0005>", "2026-11-21 09:20", "<DRUG-103>",
         "盐酸氯胺酮注射液", "2ml:50mg", "50", "mg", "静脉注射", "２", "支", "２",
         "静脉注射 50mg", "<DOCTOR-01>", "<WARD-A03>", "qd", "全角数字样例（示例占位）"],
        # 缺列：天数缺失 → 不可判定
        ["<ENCOUNTER-0003>", "<ORDER-0006>", "2026-11-21 09:22", "<DRUG-104>",
         "盐酸哌替啶注射液", "2ml:10mg", "20", "mg", "静脉注射", "1", "支", "",
         "静脉注射 20mg", "<DOCTOR-01>", "<WARD-A03>", "qd", "天数缺失（示例占位）"],
        # 生僻字：GB18030 可编码、GBK 会丢字
        ["<ENCOUNTER-0004>", "<ORDER-0007>", "2026-11-21 09:40", "<DRUG-301>",
         "复方甘草口服溶液", "100ml", "10", "ml", "口服", "1", "瓶", "1",
         "口服 10ml", "<DOCTOR-02>", "<WARD-A04>", "qd",
         f"患者诉{RARE_CHAR}字样不适（示例占位）"],
        # 超长备注：模拟 HIS 导出截断
        ["<ENCOUNTER-0004>", "<ORDER-0008>", "2026-11-21 09:45", "<DRUG-301>",
         "复方甘草口服溶液", "100ml", "10", "ml", "口服", "1", "瓶", "1",
         "口服 10ml", "<DOCTOR-02>", "<WARD-A04>", "qd", LONG_REMARK],
        # 低密度行：只有一段备注，判定信息密度不足 → 门控跳过
        ["", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "病区已核对（示例占位）"],
        # 重复表头行 → 门控跳过
        ["住院号", "医嘱号", "开立时间", "药品编码", "药品名称", "规格",
         "剂量", "剂量单位", "给药途径", "数量", "数量单位", "天数",
         "用法用量", "医师编码", "病区编码", "频次", "备注"],
    ]

    start = 3
    for offset, values in enumerate(rows):
        for col_idx, value in enumerate(values, start=1):
            ws.cell(row=start + offset, column=col_idx, value=value)
    # 空行（真实空行）
    ws.cell(row=start + len(rows) + 1, column=1, value=None)

    ws.freeze_panes = "A3"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def build_catalog(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "药品目录"
    headers = ["药品编码", "药品名称", "规格", "药品类别", "抗菌药物分级", "需皮试", "目录版本"]
    ws.append(headers)
    rows = [
        ["<DRUG-101>", "盐酸哌替啶注射液", "2ml:10mg", "麻", "", "否", "v1"],
        ["<DRUG-102>", "吗啡注射液", "1ml:10mg", "麻", "", "否", "v1"],
        ["<DRUG-103>", "盐酸氯胺酮注射液", "2ml:50mg", "精一", "", "否", "v1"],
        ["<DRUG-104>", "盐酸哌替啶注射液", "2ml:10mg", "麻", "", "否", "v1"],
        ["<DRUG-201>", "注射用头孢曲松钠", "1g", "抗菌", "限制使用", "否", "v1"],
        ["<DRUG-301>", "复方甘草口服溶液", "100ml", "普通", "非限制使用", "否", "v1"],
    ]
    for row in rows:
        ws.append(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def build_roster(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "处方权名录"
    ws.append(["医师编码", "处方权范围", "生效日期", "失效日期"])
    rows = [
        ["<DOCTOR-01>", "麻醉药品;第一类精神药品", "2020-01-01", "2099-12-31"],
        ["<DOCTOR-02>", "一般处方权", "2020-01-01", "2099-12-31"],
        ["<DOCTOR-03>", "麻醉药品;第一类精神药品", "2022-06-01", "2099-12-31"],
    ]
    for row in rows:
        ws.append(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def main() -> int:
    parser = argparse.ArgumentParser(description="生成脱敏样例数据（提药单 / 药品目录 / 处方权名录）")
    parser.add_argument("--out-dir", default="tests/samples", help="输出目录")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    build_orders(out_dir / "当批提药单样例.xlsx")
    build_catalog(out_dir / "院内药品目录.xlsx")
    build_roster(out_dir / "处方权名录.xlsx")
    print(f"已生成样例数据 → {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
