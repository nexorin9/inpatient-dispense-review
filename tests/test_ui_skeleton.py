"""主屏视觉骨架的回归测试（任务 3）。

守的是三条纪律：

1. **界面不接业务逻辑** —— ``ui/`` 不得引用判定内核与取数适配层；
2. **样式只来自 theme.qss** —— 界面代码里不写内联样式与裸色值；
3. **七态齐备** —— 七个状态都能离屏渲染出来、逐张非空、且彼此不同。

外加两条产品级约束：空态不得冒充「今天没医嘱」，动效降级后抽屉瞬时展开。
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# 离屏渲染：必须在导入 QtWidgets 之前设好
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "1")

HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")
EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\U00002B00-\U00002BFF]"
)


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication

    from inp_review.ui import theme_loader

    instance = QApplication.instance() or QApplication(sys.argv[:1])
    theme_loader.apply_theme(instance)
    return instance


@pytest.fixture()
def screen(app):
    from inp_review.ui.skeleton import SKELETON_CONFIRMED, SKELETON_PENDING, MainScreen

    window = MainScreen()
    window.set_pending_items(SKELETON_PENDING)
    window.set_confirmed_items(SKELETON_CONFIRMED)
    window.show()
    app.processEvents()
    yield window
    window.close()


def _visible_text(widget) -> str:
    """收集一个容器里所有控件的文字（标签 + 按钮）。"""

    from PySide6.QtWidgets import QWidget

    parts = []
    for child in widget.findChildren(QWidget):
        getter = getattr(child, "text", None)
        if callable(getter):
            try:
                parts.append(str(getter()))
            except TypeError:
                pass
    if callable(getattr(widget, "text", None)):
        parts.append(str(widget.text()))
    return " ".join(p for p in parts if p)


# ---------------------------------------------------------------------------
# 纪律 1：界面不接业务逻辑
# ---------------------------------------------------------------------------


def test_ui_package_does_not_touch_business_layers():
    """ui/ 里不得出现对判定内核 / 取数适配层的引用。

    界面只负责展示：条目从外面灌进来，界面不判断什么该显示、也不去取数。
    """

    forbidden = ("rules", "adapters", "dispatch", "review", "semantic", "writeback", "ccr")
    offenders = []
    for path in sorted((ROOT / "src" / "inp_review" / "ui").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for name in forbidden:
            # 只看真正的 import 语句，不看正文里偶然出现的词
            if re.search(rf"^\s*(from|import)\s+[^\n]*\b{name}\b", text, re.MULTILINE):
                offenders.append((path.name, name))
    assert offenders == [], f"界面层引用了业务层：{offenders}"


def test_ui_package_has_no_inline_stylesheet():
    """界面不得自带内联样式：外观一律来自 theme.qss（令牌真源 theme.py）。"""

    offenders = []
    for path in sorted((ROOT / "src" / "inp_review" / "ui").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        # 只查字面量样式（theme_loader 里的 setStyleSheet(load_qss()) 是装载主题本身）
        for match in re.finditer(r"""setStyleSheet\(\s*['"]([^'"]+)['"]""", text):
            if match.group(1).strip():
                offenders.append((path.name, match.group(0)))
    assert offenders == [], f"界面里出现内联样式：{offenders}"


def test_ui_package_has_no_bare_colors_or_emoji():
    """界面代码不得写裸色值；图标不许用 emoji 顶替。"""

    offenders = []
    for path in sorted((ROOT / "src" / "inp_review" / "ui").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if HEX_RE.search(text):
            offenders.append((path.name, "hex"))
        if EMOJI_RE.search(text):
            offenders.append((path.name, "emoji"))
    assert offenders == [], f"界面层出现裸色值或 emoji：{offenders}"


# ---------------------------------------------------------------------------
# 纪律 2：版面与数据模型
# ---------------------------------------------------------------------------


def test_table_model_has_expected_columns(screen):
    """核查表 6 列，顺序与主屏一致；医嘱号右对齐。"""

    from PySide6.QtCore import Qt

    from inp_review.ui.table_model import COLUMNS

    assert COLUMNS == ("医嘱号", "药品与规格", "剂量 / 途径", "触发条款", "依据短引", "操作")
    assert screen.model.columnCount() == len(COLUMNS)
    assert screen.model.rowCount() == len(screen.model.items())

    index = screen.model.index(0, 0)
    alignment = index.data(Qt.ItemDataRole.TextAlignmentRole)
    assert alignment & Qt.AlignmentFlag.AlignRight


def test_model_exposes_severity_for_delegate(screen):
    """分级词经自定义角色交给委托（QSS 会盖掉前景色，分级色由委托画）。"""

    from inp_review.ui.delegates import SEVERITY_ROLE

    index = screen.model.index(0, 3)
    assert index.data(SEVERITY_ROLE) == "阻断"
    assert screen.model.severity_at(0) == "阻断"


def test_main_screen_layout_has_one_protagonist(screen):
    """一屏一个主角：待确认表占主位，已确认栏退到右侧，三大数字在顶部。"""

    from PySide6.QtWidgets import QPushButton, QSplitter

    splitter = screen.centralWidget().layout().itemAt(2).widget()
    assert isinstance(splitter, QSplitter)
    assert splitter.count() == 2

    primary = [
        b
        for b in screen.findChildren(QPushButton)
        if b.property("variant") == "primary" and b.isVisible()
    ]
    assert len(primary) == 1, "同一屏只能有一个主按钮"
    assert screen.metric_pending is not None
    assert screen.metric_written is not None
    assert screen.metric_parity is not None


def test_drawer_shows_raw_row_and_clause(screen):
    """抽屉展开的是这一行的原始医嘱行与依据条款（不加工、不改写）。"""

    from inp_review.ui.skeleton import SKELETON_PENDING

    screen.table.selectRow(1)
    screen.drawer.show_item(SKELETON_PENDING[1])
    drawer_text = _visible_text(screen.drawer)
    assert SKELETON_PENDING[1].raw_row in drawer_text
    assert SKELETON_PENDING[1].basis_clause in drawer_text


def test_drawer_animation_respects_reduced_motion(app, monkeypatch):
    """抽屉进场 240ms；开启动效降级后改为瞬时显示。"""

    from inp_review.ui.drawer import RowDrawer
    from inp_review.ui.skeleton import SKELETON_PENDING

    drawer = RowDrawer()
    assert drawer.animation_duration() == 240

    drawer.show_item(SKELETON_PENDING[0])
    assert drawer.is_animating() is True

    monkeypatch.setenv("INP_REDUCED_MOTION", "1")
    instant = RowDrawer()
    assert instant.animation_duration() == 0
    instant.show_item(SKELETON_PENDING[0])
    assert instant.is_animating() is False
    assert instant.maximumHeight() > 0, "降级后应立即展开到位，不做位移动画"


def test_empty_state_does_not_pretend_no_orders(app):
    """空态必须给下一步动作，不得用空清单冒充「今天没医嘱」。"""

    from PySide6.QtWidgets import QWidget

    from inp_review.ui.states import empty_state_panel

    panel = empty_state_panel()
    text = _visible_text(panel)
    assert "立即拉取一次" in text, "空态必须给下一步动作"
    assert "尚未取数" in text
    # 空态要明确区分「尚未取数」与「今天没医嘱」，而不是拿一张空清单冒充后者
    assert "不代表今天没有待发药的医嘱" in text


def test_error_state_gives_next_action(app):
    """错态要说清发生了什么、现在看到什么、下一步按哪个键。"""

    from inp_review.ui.states import error_state_panel

    panel = error_state_panel("取数失败：HIS 接口未连通", "本批未更新，界面仍显示上一批次的内容。")
    text = _visible_text(panel)
    assert "重试" in text, "错态必须给出下一步动作"
    assert "HIS 接口未连通" in text
    assert "仍显示上一批次" in text


# ---------------------------------------------------------------------------
# 纪律 3：七态齐备（离屏渲染）
# ---------------------------------------------------------------------------


def test_seven_states_render_non_empty_and_distinct(tmp_path):
    """七个状态逐张渲染、逐张非空、且彼此不同（不是同一张图复制七遍）。"""

    out = tmp_path / "ui-states"
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "render_ui_states.py"), "--out", str(out), "--no-mirror"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert result.returncode == 0, result.stderr[-2000:]

    shots = sorted(out.glob("*.png"))
    assert len(shots) == 7, f"七态截图应有 7 张，实际 {len(shots)}：{[p.name for p in shots]}"
    for shot in shots:
        assert shot.stat().st_size > 0, f"{shot.name} 为空"

    digests = {hashlib.sha256(p.read_bytes()).hexdigest() for p in shots}
    assert len(digests) == 7, "有状态渲染成了同一张图"


def test_theme_qss_focus_rules_come_after_variants():
    """焦点环必须排在 variant 规则之后。

    Qt 的样式表级联里，属性选择器与伪状态同权重时按源码顺序裁决 ——
    焦点规则排在前面会被 ``[variant="primary"]`` 覆盖掉，焦点环就永远不显示
    （这是实测踩过的坑：聚焦前后整窗逐像素比对 0 差异）。
    """

    qss = (ROOT / "theme.qss").read_text(encoding="utf-8")
    focus_pos = qss.index('QPushButton[variant="primary"]:focus')
    variant_pos = qss.index('QPushButton[variant="primary"] {')
    assert focus_pos > variant_pos, "焦点环规则必须排在 variant 规则之后"
    assert "QPushButton[variant=\"primary\"]:focus" in qss


def test_icon_renderer_produces_non_empty_pixmap(app):
    """图标渲染链路可用（QSvgRenderer 的 render 需要矩形而不是尺寸）。"""

    from inp_review.ui.icons import render_pixmap

    pixmap = render_pixmap("circle-check", 16)
    assert not pixmap.isNull()
    assert pixmap.width() == 16
