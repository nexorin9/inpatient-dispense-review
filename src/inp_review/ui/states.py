"""七态面板：默认 / 悬停 / 按下 / 焦点可见 / 禁用 / 加载 / 空与错。

前四态（悬停、按下、焦点可见、禁用）由控件自身的交互状态承担，样式在
``theme.qss`` 里；本模块负责**加载态、空态与错态**这三块需要成段文案的区域。

文案纪律（来自视觉目标卡与合规语境）：

- 空态必须给**下一步动作**，不得用一张空清单冒充「今天没医嘱」；
- 错态必须说清**发生了什么、现在看到的是什么、下一步按哪个键**；
- 图标一律走 Lucide SVG（``assets/icons/``），禁止 emoji 当图标。
"""

from __future__ import annotations

from enum import Enum

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class UIState(str, Enum):
    """主屏可切换的行为态。

    「空」与「错」在设计基线里算同一格（七态：默认 / 悬停 / 按下 / 焦点可见 /
    禁用 / 加载 / 空与错），截图时合成一张并排对照图。
    """

    DEFAULT = "default"
    HOVER = "hover"
    PRESSED = "pressed"
    FOCUS = "focus"
    DISABLED = "disabled"
    LOADING = "loading"
    EMPTY = "empty"
    ERROR = "error"


def icon_pixmap(name: str, size: int = 20, color: str | None = None) -> QPixmap:
    """取一枚 Lucide SVG 图标（运行期着色）。"""

    from .icons import render_pixmap

    return render_pixmap(name, size=size, color=color)


def _muted_color() -> str:
    from .theme_loader import tokens

    return tokens()["color"]["text_muted"]


def _placeholder_color() -> str:
    from .theme_loader import tokens

    return tokens()["color"]["text_placeholder"]


def _danger_color() -> str:
    from .theme_loader import tokens

    return tokens()["color"]["danger"]


def _icon_badge(pixmap: QPixmap) -> QLabel:
    """把图标放进一个浅底圆角方块里（图标本身不带背景，挂在页面底上看不清）。"""

    holder = QLabel()
    holder.setPixmap(pixmap)
    holder.setAlignment(Qt.AlignmentFlag.AlignCenter)
    holder.setFixedSize(40, 40)
    holder.setProperty("role", "sunken")
    return holder


def _panel(icon_name: str, icon_color: str, headline: str, body: str, action: str, variant: str) -> QWidget:
    """空态 / 错态共用的版式：图标 + 标题 + 说明 + 一个下一步动作。

    版式纪律：内容**整体靠上**，标题与说明贴在一起，按钮紧随其后 —— 面板被拉高时
    不能让标题飘到顶上、说明沉到底下（那样读起来像两张不相干的卡片）。
    """

    from .theme_loader import tokens

    space = tokens()["space"]

    frame = QFrame()
    frame.setProperty("role", "card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(space["6"], space["6"], space["6"], space["6"])
    layout.setSpacing(space["3"])

    row = QHBoxLayout()
    row.setSpacing(space["3"])
    row.setAlignment(Qt.AlignmentFlag.AlignTop)
    row.addWidget(_icon_badge(icon_pixmap(icon_name, 20, icon_color)), 0, Qt.AlignmentFlag.AlignTop)
    texts = QVBoxLayout()
    texts.setSpacing(space["1"])

    title = QLabel(headline)
    title.setProperty("role", "section")
    texts.addWidget(title)

    detail = QLabel(body)
    detail.setProperty("role", "muted")
    detail.setWordWrap(True)
    texts.addWidget(detail)
    texts.addStretch(1)
    row.addLayout(texts, 1)
    layout.addLayout(row)

    button = QPushButton(action)
    button.setProperty("variant", variant)
    button.setProperty("size", "sm")
    layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
    layout.addStretch(1)

    frame._action_button = button  # noqa: SLF001 - 供后续任务接线
    return frame


def empty_state_panel() -> QWidget:
    """空态：还没有拉取到当批医嘱。

    文案明确区分「还没取数」与「今天没医嘱」—— 后者是数据事实，不能用一张
    空表冒充。
    """

    return _panel(
        "clipboard-list",
        _placeholder_color(),
        "还没有拉取当批医嘱",
        "把 HIS 导出的提药单放进本目录，或点托盘菜单「立即拉取一次」。"
        "这里显示的是「尚未取数」，不代表今天没有待发药的医嘱。",
        "立即拉取一次",
        "primary",
    )


def error_state_panel(headline: str, body: str, action: str = "重试拉取") -> QWidget:
    """错态：取数或判定失败，必须给下一步动作。"""

    return _panel("circle-alert", _danger_color(), headline, body, action, "danger")


def loading_state_panel(done: int = 0, total: int = 0) -> QWidget:
    """加载态：进度条 + 已完成行数（核查类产品的加载必须给进度，不能只有转圈）。"""

    from .theme_loader import tokens

    space = tokens()["space"]

    frame = QFrame()
    frame.setProperty("role", "card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(space["6"], space["6"], space["6"], space["6"])
    layout.setSpacing(space["3"])

    row = QHBoxLayout()
    row.setSpacing(space["3"])
    row.setAlignment(Qt.AlignmentFlag.AlignTop)
    row.addWidget(_icon_badge(icon_pixmap("loader-circle", 20, _muted_color())), 0, Qt.AlignmentFlag.AlignTop)
    text = QLabel("正在判定 · 已完成 0 / 0 行" if not total else f"正在判定 · 已完成 {done} / {total} 行")
    text.setProperty("role", "section")
    row.addWidget(text, 1)
    layout.addLayout(row)

    hint = QLabel("判定期间可切到上一批次查看，历史批次不受影响。")
    hint.setProperty("role", "muted")
    layout.addWidget(hint)

    bar = QProgressBar()
    bar.setProperty("variant", "slim")
    bar.setTextVisible(False)
    bar.setRange(0, max(total, 1))
    bar.setValue(min(done, max(total, 1)))
    layout.addWidget(bar)
    layout.addStretch(1)

    return frame
