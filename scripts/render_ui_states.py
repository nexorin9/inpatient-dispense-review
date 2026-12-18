#!/usr/bin/env python3
"""离屏渲染主屏骨架的七个状态 → /tmp/ui-states/。

七态 = 默认 / 悬停 / 按下 / 焦点可见 / 禁用 / 加载 / 空与错（空态与错态并排
合成一张，对应设计基线里「空与错」这一格）。

这是**真实渲染**：离屏 Qt 加载真实 ``theme.qss``，用真实控件事件（鼠标移动、
鼠标按下、焦点）驱动状态，再 ``grab()`` 抓图。不是设计稿。

用法::

    python scripts/render_ui_states.py            # 落到 /tmp/ui-states/
    python scripts/render_ui_states.py --out DIR  # 换目录

依赖 PySide6；离屏渲染（QT_QPA_PLATFORM=offscreen），不需要显示器。
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "2")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from inp_review.ui import theme_loader  # noqa: E402
from inp_review.ui.skeleton import (  # noqa: E402
    SKELETON_CONFIRMED,
    SKELETON_PENDING,
    MainScreen,
)
from inp_review.ui.states import UIState, empty_state_panel, error_state_panel  # noqa: E402

DEFAULT_OUT = Path("/tmp/ui-states")
MIRROR_DIR = ROOT / "docs" / "screenshots"


def _build_screen(app: QApplication) -> MainScreen:
    """造一个填好占位数据的主屏（脱敏占位符，非真实院内数据）。"""

    screen = MainScreen()
    screen.set_pending_items(SKELETON_PENDING)
    screen.set_confirmed_items(SKELETON_CONFIRMED)
    screen.set_metrics(written_back=len(SKELETON_CONFIRMED), parity=0.97)
    screen.set_batch_summary(
        {
            "input_rows": 812,
            "gated_out_rows": 118,
            "hit_count": 12,
            "undecidable_count": 5,
            "catalog_version": "2026-11",
        }
    )
    screen.set_status("批次 <BATCH-20261118-01> · 目录版本 2026-11 · 判定耗时 41.8s · 一致率 97%")
    screen.resize(1440, 860)
    screen.show()
    app.processEvents()
    return screen


def _row_point(screen: MainScreen, row: int) -> QPoint:
    """表格里某一行中心点（用于合成悬停 / 按下事件）。"""

    viewport = screen.table.viewport()
    rect = screen.table.visualRect(screen.model.index(row, 1))
    return QPoint(int(rect.center().x()), int(rect.center().y()))


def _grab(widget: QWidget, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    widget.grab().save(str(path))
    return path


def _grab_with_focus(widget: QWidget, focus_target: QWidget, path: Path) -> Path:
    """抓整窗并保留焦点控件的焦点环。

    Qt 的离屏渲染路径有个坑：``grab()`` 整个父窗口时，子控件的焦点环不会
    被画出来（逐像素比对：聚焦前后 0 个像素不同），而单独 ``grab()`` 该控件
    是画得出来的。所以这里单独抓一次焦点控件再贴回原位 —— 两张都是真实
    渲染，不做手工描边。
    """

    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QPainter

    window_image = widget.grab().toImage()
    focus_image = focus_target.grab().toImage()
    offset = focus_target.mapTo(widget, QPoint(0, 0))
    painter = QPainter(window_image)
    painter.drawImage(offset, focus_image)
    painter.end()

    path.parent.mkdir(parents=True, exist_ok=True)
    window_image.save(str(path))
    return path


def _settle(app: QApplication, screen: MainScreen, ms: int = 320) -> None:
    """等抽屉的 240ms 进场动效跑完再抓图（动效没跑完抓到的是半开状态）。"""

    QTest.qWait(ms)
    app.processEvents()


def render_default(app: QApplication, out: Path) -> Path:
    screen = _build_screen(app)
    screen.table.selectRow(0)
    app.processEvents()
    _settle(app, screen)
    path = _grab(screen, out / "01-default.png")
    screen.close()
    return path


def render_hover(app: QApplication, out: Path) -> Path:
    screen = _build_screen(app)
    screen.table.selectRow(0)
    app.processEvents()
    _settle(app, screen)
    point = _row_point(screen, 1)
    QTest.mouseMove(screen.table.viewport(), point)
    app.processEvents()
    path = _grab(screen, out / "02-hover.png")
    screen.close()
    return path


def render_pressed(app: QApplication, out: Path) -> Path:
    screen = _build_screen(app)
    screen.table.selectRow(0)
    app.processEvents()
    _settle(app, screen)
    # 按下不松开：让控件停在 :pressed 态
    QTest.mousePress(screen.btn_writeback, Qt.MouseButton.LeftButton)
    app.processEvents()
    path = _grab(screen, out / "03-pressed.png")
    QTest.mouseRelease(screen.btn_writeback, Qt.MouseButton.LeftButton)
    screen.close()
    return path


def render_focus(app: QApplication, out: Path) -> Path:
    screen = _build_screen(app)
    screen.table.selectRow(0)
    screen.btn_writeback.setFocus()
    app.processEvents()
    _settle(app, screen)
    path = _grab_with_focus(screen, screen.btn_writeback, out / "04-focus.png")
    screen.close()
    return path


def render_disabled(app: QApplication, out: Path) -> Path:
    screen = _build_screen(app)
    screen.table.selectRow(0)
    # 凭据未配置时的常态：写回与导出不可用
    screen.btn_writeback.setEnabled(False)
    screen.btn_export.setEnabled(False)
    app.processEvents()
    _settle(app, screen)
    path = _grab(screen, out / "05-disabled.png")
    screen.close()
    return path


def render_loading(app: QApplication, out: Path) -> Path:
    screen = _build_screen(app)
    screen.set_state(UIState.LOADING)
    app.processEvents()
    path = _grab(screen, out / "06-loading.png")
    screen.close()
    return path


def render_empty_and_error(app: QApplication, out: Path) -> Path:
    """空态与错态并排：同一处入口的两面，合成一张图。"""

    from inp_review.ui.theme_loader import tokens

    space = tokens()["space"]

    win = QWidget()
    win.setWindowTitle("主屏骨架 · 空态与错态")
    root = QVBoxLayout(win)
    root.setContentsMargins(space["6"], space["5"], space["6"], space["5"])
    root.setSpacing(space["3"])

    title = QLabel("空态与错态 · 都不是「今天没医嘱」")
    title.setProperty("role", "title")
    root.addWidget(title)

    hint = QLabel("空态说明尚未取数并给出下一步；错态说明发生了什么、现在看到的是什么、按哪个键重试。")
    hint.setProperty("role", "muted")
    root.addWidget(hint)

    row = QHBoxLayout()
    row.setSpacing(space["4"])
    empty = empty_state_panel()
    error = error_state_panel(
        "取数失败：HIS 接口未连通",
        "本批未更新，界面仍显示上一批次的内容。连续失败会记入批次摘要，不会把空清单当成「今天没医嘱」。",
    )
    row.addWidget(empty, 1)
    row.addWidget(error, 1)
    root.addLayout(row, 1)

    win.resize(1440, 520)
    win.show()
    app.processEvents()
    path = _grab(win, out / "07-empty-and-error.png")
    win.close()
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="渲染主屏骨架的七个状态")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="输出目录（默认 /tmp/ui-states）")
    parser.add_argument("--no-mirror", action="store_true", help="不复制到 docs/screenshots/")
    args = parser.parse_args(argv)

    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv[:1])
    theme_loader.apply_theme(app)

    renderers = (
        render_default,
        render_hover,
        render_pressed,
        render_focus,
        render_disabled,
        render_loading,
        render_empty_and_error,
    )
    paths = []
    for renderer in renderers:
        path = renderer(app, out)
        size = path.stat().st_size
        if size == 0:
            print(f"[失败] {path} 为空", file=sys.stderr)
            return 1
        print(f"[状态] {path}（{size} 字节）")
        paths.append(path)

    if not args.no_mirror:
        MIRROR_DIR.mkdir(parents=True, exist_ok=True)
        for path in paths:
            target = MIRROR_DIR / f"skeleton-{path.name}"
            target.write_bytes(path.read_bytes())
            print(f"[镜像] {target.relative_to(ROOT)}")

    print(f"共 {len(paths)} 张，逐张非空")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
