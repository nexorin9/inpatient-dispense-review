"""行内抽屉：点一条结论就看到「凭什么这么判」。

抽屉挂在待确认表下方，内容是这一行对应的**原始医嘱行**与**依据条款**——
这是本产品自己的那一下：结论旁边紧跟一个可点的原文锚点，药师不用回查导出表。

进场动效 240ms（令牌 ``duration.panel``）；开启动效降级（``prefers-reduced-motion``
契约）后改为瞬时显示，只保留状态变化，不做位移动画。
"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from .table_model import PendingItem


class RowDrawer(QFrame):
    """行内抽屉（骨架占位）。

    只展示传入的字符串，不做判定、不取数。
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setProperty("role", "drawer")
        self.setVisible(False)
        self.setMaximumHeight(0)

        from .theme_loader import tokens

        space = tokens()["space"]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(space["4"], space["3"], space["4"], space["3"])
        layout.setSpacing(space["2"])

        head = QHBoxLayout()
        head.setSpacing(space["2"])

        self._title = QLabel("原始医嘱行")
        self._title.setProperty("role", "section")
        head.addWidget(self._title)

        self._clause = QLabel("——")
        self._clause.setProperty("role", "muted")
        head.addWidget(self._clause, 1)

        self._severity = QLabel("")
        self._severity.setProperty("role", "muted")
        head.addWidget(self._severity)
        layout.addLayout(head)

        self._raw = QLabel("——")
        self._raw.setWordWrap(True)
        self._raw.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._raw.setProperty("role", "muted")
        layout.addWidget(self._raw)

        self._anim = QPropertyAnimation(self, b"maximumHeight", self)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    # -- 对外接口 --------------------------------------------------------
    def show_item(self, item: PendingItem | None) -> None:
        """展开抽屉显示某一条；传 None 表示收起。"""

        if item is None:
            self.close_drawer()
            return

        self._title.setText(f"原始医嘱行 · 第 {item.row_no} 行" if item.row_no else "原始医嘱行")
        self._clause.setText(item.basis_clause or "——")
        self._severity.setText(item.severity)
        self._raw.setText(item.raw_row or "（本行原文尚未取回）")
        self.open_drawer()

    def open_drawer(self) -> None:
        self.setVisible(True)
        height = max(self.sizeHint().height(), 1)
        duration = self.animation_duration()
        if duration <= 0:
            self._anim.stop()
            self.setMaximumHeight(height)
            return
        self._anim.stop()
        self._anim.setDuration(duration)
        self._anim.setStartValue(0)
        self._anim.setEndValue(height)
        self._anim.setProperty("targetHeight", height)
        self._anim.start()

    def close_drawer(self) -> None:
        duration = self.animation_duration()
        if duration <= 0:
            self._anim.stop()
            self.setMaximumHeight(0)
            self.setVisible(False)
            return
        self._anim.stop()
        self._anim.setDuration(duration)
        self._anim.setStartValue(self.maximumHeight())
        self._anim.setEndValue(0)
        self._anim.finished.connect(self._on_closed)
        self._anim.start()

    def animation_duration(self) -> int:
        """本次进出场动效时长（毫秒）；降级开关打开时为 0。"""

        from .theme_loader import motion_duration, reduced_motion_enabled

        return motion_duration("panel", reduced_motion=reduced_motion_enabled())

    def is_animating(self) -> bool:
        return self._anim.state() == QPropertyAnimation.State.Running

    # -- 内部 ------------------------------------------------------------
    def _on_closed(self) -> None:
        if self._anim.endValue() == 0:
            self.setVisible(False)
