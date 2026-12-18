"""表格绘制委托：分级标记与分级标签。

为什么自己画：**带样式表（QSS）时，Qt 绘制表格单元格的颜色一律从样式表解析，
模型的 ``ForegroundRole`` / ``BackgroundRole`` 会被盖掉**（实测：模型给
danger / danger_soft，渲染出来仍是 text / surface）。所以分级色改由委托自己画：

- 行首竖条：阻断级行在行左端画一条 3px 语义色竖条（视觉目标卡里的「首行左端
  一条分级标记」），非阻断行不画；
- 分级标签：触发条款列画一枚圆角标签（淡底 + 实色文字），再画规则说明。
  标签颜色取自令牌；文字仍写「阻断 / 待裁定 / 提示」，颜色只是辅助，不单独承载含义。

委托只画，不判断 —— 分级从模型取，规则从条目取。
"""

from __future__ import annotations

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

# 模型侧存放分级词的自定义角色
SEVERITY_ROLE = int(Qt.ItemDataRole.UserRole) + 1

# 触发条款列（与 table_model.COLUMNS 的序号一致）
SEVERITY_COLUMN = 3
# 医嘱号列：行首竖条画在这里
ACCENT_COLUMN = 0

SEVERITY_TONE = {
    "阻断": ("danger_soft", "danger"),
    "待裁定": ("warning_soft", "warning"),
    "提示": ("info_soft", "info"),
}


def _palette() -> dict:
    from .theme_loader import tokens

    return tokens()["color"]


def _radius() -> int:
    from .theme_loader import tokens

    return int(tokens()["radius"]["sm"])


def _font_size() -> int:
    from .theme_loader import tokens

    return int(tokens()["font"]["size_xs"])


class SeverityDelegate(QStyledItemDelegate):
    """给待确认清单画分级竖条与分级标签。"""

    def paint(self, painter: QPainter, option, index) -> None:
        severity = self._severity_of(index)
        column = index.column()

        if column == SEVERITY_COLUMN and severity:
            self._paint_chip(painter, option, index, severity)
            return

        super().paint(painter, option, index)

        if column == ACCENT_COLUMN and severity == "阻断":
            self._paint_accent(painter, option)

    # -- 内部 ------------------------------------------------------------
    @staticmethod
    def _severity_of(index) -> str:
        value = index.data(SEVERITY_ROLE)
        return str(value) if value else ""

    @staticmethod
    def _row_background(option, index) -> QColor:
        """行底色：选中 / 悬停用主色淡底，否则隔行用 surface_soft。

        与 theme.qss 的 ``alternate-background-color`` 同一口径，取值也来自令牌
        （不在代码里写死颜色）。这里不调用 style.drawPrimitive —— 带样式表时
        该调用会回调视图再进入委托，形成递归。
        """

        palette = _palette()
        state = option.state
        if state & QStyle.StateFlag.State_Selected or state & QStyle.StateFlag.State_MouseOver:
            return QColor(palette["primary_soft"])
        if index.row() % 2:
            return QColor(palette["surface_soft"])
        return QColor(palette["surface"])

    @staticmethod
    def _paint_accent(painter: QPainter, option) -> None:
        """行首竖条：阻断级行左端一条 3px 语义色竖条。"""

        palette = _palette()
        rect = option.rect
        bar = QRectF(rect.left() + 2, rect.top() + 4, 3, rect.height() - 8)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(palette["danger"]))
        painter.drawRoundedRect(bar, 1.5, 1.5)
        painter.restore()

    def _paint_chip(self, painter: QPainter, option, index, severity: str) -> None:
        """触发条款列：行底 + 一枚圆角分级标签 + 规则说明。"""

        painter.save()
        painter.fillRect(option.rect, self._row_background(option, index))

        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        head, _, tail = text.partition(" · ")
        palette = _palette()
        soft_key, strong_key = SEVERITY_TONE.get(severity, ("surface_soft", "text_muted"))

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        font = painter.font()
        font.setPointSizeF(max(6.0, _font_size() * 0.75))
        painter.setFont(font)
        metrics = painter.fontMetrics()

        chip_text = head or severity
        chip_width = metrics.horizontalAdvance(chip_text) + 16
        chip_rect = QRectF(option.rect.left() + 8, option.rect.center().y() - 9, chip_width, 18)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(palette[soft_key]))
        painter.drawRoundedRect(chip_rect, _radius(), _radius())

        painter.setPen(QColor(palette[strong_key]))
        painter.drawText(chip_rect, Qt.AlignmentFlag.AlignCenter, chip_text)

        if tail:
            text_rect = QRect(
                int(chip_rect.right()) + 8,
                option.rect.top(),
                max(0, option.rect.right() - int(chip_rect.right()) - 12),
                option.rect.height(),
            )
            painter.setPen(QColor(palette["text"]))
            painter.drawText(
                text_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                metrics.elidedText(tail, Qt.TextElideMode.ElideRight, text_rect.width()),
            )
        painter.restore()
