#!/usr/bin/env python3
"""追加两张真实证据截图：终端会话（slice + export 真实回显）与导出 xlsx 真实片段。

内容来自真实命令 subprocess 回显与真实导出的 xlsx（openpyxl 读取），
不手写、不编造。图中数据全部为脱敏占位符，无姓名 / 身份证 / 联系方式 / 诊断全文。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtWidgets import QApplication, QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget  # noqa: E402
from PySide6.QtGui import QFont, QColor  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

OUT = ROOT / "docs" / "screenshots"
ENV = dict(os.environ, PYTHONPATH=str(ROOT / "src"))


def _run(cmd: list[str]) -> str:
    p = subprocess.run(cmd, cwd=ROOT, env=ENV, capture_output=True, text=True)
    return (p.stdout + p.stderr).rstrip()


def terminal_image() -> None:
    lines = [
        "$ python -m inp_review slice --input tests/samples/当批提药单样例.xlsx \\",
        "      --out out/verdicts.csv --summary out/batch-summary.json",
        _run([sys.executable, "-m", "inp_review", "slice",
              "--input", "tests/samples/当批提药单样例.xlsx",
              "--out", "out/verdicts.csv", "--summary", "out/batch-summary.json"]),
        "",
        "$ python -m inp_review export --input out/verdicts.csv \\",
        "      --out out/发药前待确认清单.xlsx",
        _run([sys.executable, "-m", "inp_review", "export",
              "--input", "out/verdicts.csv",
              "--out", "out/发药前待确认清单.xlsx"]),
        "",
        "$ python -m inp_review parity --input tests/samples/当批提药单样例.xlsx",
        _run([sys.executable, "-m", "inp_review", "parity",
              "--input", "tests/samples/当批提药单样例.xlsx"]),
    ]
    text = "\n".join(lines)

    app = QApplication.instance() or QApplication([])
    w = QWidget()
    w.setWindowTitle("真实终端会话回显")
    w.setStyleSheet("background:rgb(13,17,23);")
    lay = QVBoxLayout(w)
    lay.setContentsMargins(16, 16, 16, 16)
    lbl = QLabel(text)
    lbl.setStyleSheet(
        "color:rgb(201,209,217); background:rgb(22,27,34); border:1px solid rgb(48,54,61); "
        "border-radius:6px; padding:14px; font-family:'Menlo','Consolas',monospace;"
    )
    lbl.setFont(QFont("Menlo", 11))
    lay.addWidget(lbl)
    w.resize(1000, 560)
    w.grab().save(str(OUT / "run-07-terminal.png"))


def xlsx_image() -> None:
    wb = load_workbook(ROOT / "out" / "发药前待确认清单.xlsx", data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    # 标题行 + 表头 + 数据（最多 6 条）
    show = rows[:8]
    ncols = max(len(r) for r in show)
    ncols = min(ncols, 8)

    app = QApplication.instance() or QApplication([])
    table = QTableWidget(len(show), ncols)
    table.setStyleSheet(
        "QTableWidget{background:rgb(255,255,255);color:rgb(31,35,41);border:1px solid rgb(208,215,222);}"
        "QHeaderView::section{background:rgb(242,244,247);color:rgb(31,35,41);"
        "border:1px solid rgb(208,215,222);padding:4px;font-weight:600;}"
    )
    table.setFont(QFont("Menlo", 10))
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    for ri, row in enumerate(show):
        for ci in range(ncols):
            val = row[ci] if ci < len(row) else None
            item = QTableWidgetItem("" if val is None else str(val))
            if ri >= 2:
                item.setForeground(QColor(31, 35, 41))
            table.setItem(ri, ci, item)
    table.resize(1160, 460)
    table.grab().save(str(OUT / "run-08-xlsx.png"))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    terminal_image()
    xlsx_image()
    for name in ("run-07-terminal.png", "run-08-xlsx.png"):
        p = OUT / name
        assert p.stat().st_size > 1000, f"证据图为空：{p}"
        print(f"{name} {p.stat().st_size} bytes")


if __name__ == "__main__":
    main()
