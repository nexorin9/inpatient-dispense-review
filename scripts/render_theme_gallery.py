#!/usr/bin/env python3
"""渲染 theme.qss 的真实控件样张 → docs/screenshots/。

这是**真实渲染**（离屏 Qt 加载 theme.qss 后 grab 出来的图），不是设计稿；
它证明令牌层落到控件上的样子：控件外观、表格密度、等宽数字。

用法::

    python scripts/render_theme_gallery.py

依赖 PySide6；离屏渲染（QT_QPA_PLATFORM=offscreen），不需要显示器。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "2")

from PySide6.QtCore import QAbstractTableModel, Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QStatusBar,
    QTabWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from inp_review.ui import theme_loader  # noqa: E402

SHOTS = ROOT / "docs" / "screenshots"


class _SampleRows(QAbstractTableModel):
    """样例行（脱敏占位数据，非真实院内数据）。"""

    HEADERS = ["医嘱号", "药品与规格", "剂量 / 途径", "触发条款", "依据短引"]
    ROWS = [
        ["<ORDER-0001>", "哌替啶 50mg × 1 支", "50mg 肌注 q6h", "R1 麻醉药品逐日开具", "单日开具量超过 1 日常量"],
        ["<ORDER-0002>", "头孢曲松 1g × 3 支", "1g 静滴 qd", "R4 抗菌药物分级授权", "该病区无特殊使用级授权记录"],
        ["<ORDER-0003>", "地西泮 5mg × 10 片", "5mg 口服 qn", "R5 处方权名录", "开单医师不在麻精处方权名录内"],
        ["<ORDER-0004>", "青霉素钠 80 万 × 4 支", "80万U 静滴 qd", "R8 皮试要求", "医嘱未带皮试结果字段"],
        ["<ORDER-0005>", "泮托拉唑 40mg × 6 支", "40mg 静滴 qd", "——", "未命中任何待确认规则"],
        ["<ORDER-0006>", "盐酸右美托咪定 200μg", "200μg 泵入 24h", "R12 超常处方频次", "同窗内 3 天累计 5 次"],
    ]

    def rowCount(self, parent=None) -> int:  # noqa: N802 - Qt 命名
        return len(self.ROWS)

    def columnCount(self, parent=None) -> int:  # noqa: N802 - Qt 命名
        return len(self.HEADERS)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole:
            return self.ROWS[index.row()][index.column()]
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if index.column() == 0:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.HEADERS[section]
        return None


def _style_widget(widget: QWidget) -> QWidget:
    widget.setStyleSheet("")  # 全局 theme.qss 已生效
    return widget


def render_controls(app: QApplication) -> Path:
    """控件样张：按钮四态 / 输入四态 / 勾选 / 下拉 / 进度 / 标签页。"""

    win = QMainWindow()
    win.setWindowTitle("主题样张 · 控件")
    page = QWidget()
    root = QVBoxLayout(page)
    root.setContentsMargins(24, 20, 24, 20)
    root.setSpacing(16)
    win.setCentralWidget(page)

    title = QLabel("住院药房发药用药合规复核 · 主题样张")
    title.setProperty("role", "title")
    root.addWidget(title)

    hint = QLabel("颜色 / 字号 / 间距 / 圆角全部取自 theme.py 令牌；此处为真实渲染。")
    hint.setProperty("role", "muted")
    root.addWidget(hint)

    row1 = QHBoxLayout()
    row1.setSpacing(8)
    for text, variant, size in (
        ("确认并写回", "primary", ""),
        ("驳回", "danger", ""),
        ("导出清单", "", ""),
        ("仅看规则层", "ghost", ""),
    ):
        btn = QPushButton(text)
        btn.setProperty("variant", variant)
        if size:
            btn.setProperty("size", size)
        row1.addWidget(btn)
    disabled = QPushButton("写回（凭据未配置）")
    disabled.setProperty("variant", "primary")
    disabled.setEnabled(False)
    row1.addWidget(disabled)
    row1.addStretch(1)
    root.addLayout(row1)

    row2 = QHBoxLayout()
    row2.setSpacing(8)
    line = QLineEdit("<ORDER-0001>")
    line.setPlaceholderText("按医嘱号检索")
    row2.addWidget(line)

    invalid = QLineEdit("头孢曲松")
    invalid.setProperty("invalid", "true")
    invalid.setToolTip("药品码在院内目录中命中 0 条")
    row2.addWidget(invalid)

    disabled_line = QLineEdit("HIS 接口取数失败")
    disabled_line.setEnabled(False)
    row2.addWidget(disabled_line)

    combo = QComboBox()
    combo.addItems(["全部层级", "规则层", "语义层", "待药师裁定"])
    row2.addWidget(combo)
    row2.addStretch(1)
    root.addLayout(row2)

    row3 = QHBoxLayout()
    row3.setSpacing(16)
    for text, state in (("本批全部确认", False), ("仅确认阻断级", False), ("跟随目录版本（未确认）", True)):
        box = QCheckBox(text)
        box.setChecked(state)
        box.setEnabled(not state)
        row3.addWidget(box)
    progress = QProgressBar()
    progress.setProperty("variant", "slim")
    progress.setValue(58)
    progress.setTextVisible(False)
    progress.setMaximumWidth(220)
    row3.addWidget(progress)
    progress_text = QLabel("正在判定 · 已完成 412 / 812 行")
    progress_text.setProperty("role", "muted")
    row3.addWidget(progress_text)
    row3.addStretch(1)
    root.addLayout(row3)

    tabs = QTabWidget()
    tabs.addTab(_build_table(), "待确认（12）")
    tabs.addTab(QWidget(), "已确认（5）")
    tabs.addTab(QWidget(), "批次账")
    tabs.setMaximumHeight(320)
    root.addWidget(tabs)

    status = QStatusBar()
    status.showMessage("批次 <BATCH-0001> · 目录版本 2026-11 · 判定耗时 12.4s · 一致率 1.00")
    win.setStatusBar(status)

    win.resize(1080, 620)
    win.show()
    app.processEvents()
    line.setFocus()
    app.processEvents()
    out = SHOTS / "theme-gallery-controls.png"
    win.grab().save(str(out))
    win.close()
    return out


def _build_table() -> QWidget:
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 0, 0, 0)
    table = QTableView()
    table.setModel(_SampleRows())
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.verticalHeader().setDefaultSectionSize(36)
    table.verticalHeader().setVisible(False)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
    header.setFixedHeight(40)
    font = QFont(table.font())
    try:
        from PySide6.QtGui import QFont as _QFont

        font.setFeature(_QFont.Tag("tnum"), 1)
    except Exception:  # noqa: BLE001
        pass
    table.setFont(font)
    table.selectRow(1)
    layout.addWidget(table)
    return page


def render_table(app: QApplication) -> Path:
    """表格样张：待确认清单的密度、粘性表头、隔行、等宽数字。"""

    win = QWidget()
    win.setWindowTitle("主题样张 · 表格")
    root = QVBoxLayout(win)
    root.setContentsMargins(24, 20, 24, 20)
    root.setSpacing(12)

    title = QLabel("发药前待确认清单 · 主题样张")
    title.setProperty("role", "title")
    root.addWidget(title)

    table = QTableView()
    table.setModel(_SampleRows())
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.verticalHeader().setDefaultSectionSize(36)
    table.verticalHeader().setVisible(False)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
    header.setFixedHeight(40)
    font = QFont(table.font())
    try:
        from PySide6.QtGui import QFont as _QFont

        font.setFeature(_QFont.Tag("tnum"), 1)
    except Exception:  # noqa: BLE001
        pass
    table.setFont(font)
    table.selectRow(0)
    root.addWidget(table)

    win.resize(1080, 420)
    win.show()
    app.processEvents()
    out = SHOTS / "theme-gallery-table.png"
    win.grab().save(str(out))
    win.close()
    return out


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv[:1])
    theme_loader.apply_theme(app)

    paths = [render_controls(app), render_table(app)]
    for path in paths:
        size = path.stat().st_size
        print(f"[样张] {path.relative_to(ROOT)}（{size} 字节）")
        if size == 0:
            print("[失败] 样张为空", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
