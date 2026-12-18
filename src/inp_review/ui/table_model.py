"""待确认清单的表格模型（展示层）。

本模块只负责**把已经算好的条目摆成表格**：数据由外部以 ``PendingItem``
传入，界面层不做任何判定、不做任何取数、不碰判定内核与取数适配层
（这是任务 3 的硬约束：视觉骨架不接业务逻辑）。

列结构与主屏一致：医嘱号 / 药品与规格 / 剂量途径 / 触发条款 / 依据短引 / 操作。
数值列右对齐并用等宽数字（tabular 契约见 tokens.json → font.numeric_variant）。
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt

from .delegates import SEVERITY_ROLE

# 列序即屏幕从左到右的顺序
COLUMNS: tuple[str, ...] = (
    "医嘱号",
    "药品与规格",
    "剂量 / 途径",
    "触发条款",
    "依据短引",
    "操作",
)

# 分级口径（文字承担含义，颜色只是辅助，不单独承载信息）
SEVERITY_BLOCK = "阻断"
SEVERITY_ADJUDICATE = "待裁定"
SEVERITY_HINT = "提示"


@dataclass(frozen=True)
class PendingItem:
    """一条待确认条目（纯展示记录）。

    ``raw_row`` 与 ``basis_clause`` 是抽屉要显示的内容：原始医嘱行与依据条款，
    供药师核对「凭什么这么判」。这里只存字符串，不存任何判定过程。
    """

    order_no: str
    drug_text: str
    dose_route: str
    rule_text: str
    basis_quote: str
    action_text: str = "展开原文"
    severity: str = SEVERITY_BLOCK
    raw_row: str = ""
    basis_clause: str = ""
    row_no: int = 0


@dataclass(frozen=True)
class ConfirmedItem:
    """一条已确认条目（回执号与确认时间由写回流程回填）。"""

    order_no: str
    drug_text: str
    receipt_no: str = ""
    confirmed_at: str = ""


class PendingTableModel(QAbstractTableModel):
    """待确认清单的表格模型。

    只做展示：条目从外部灌进来，界面不自己判断什么该显示。
    """

    def __init__(self, items: list[PendingItem] | None = None, parent=None) -> None:
        super().__init__(parent)
        self._items: list[PendingItem] = list(items or [])

    # -- Qt 接口 ---------------------------------------------------------
    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802 - Qt 命名
        return 0 if parent.isValid() else len(self._items)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802 - Qt 命名
        return 0 if parent.isValid() else len(COLUMNS)

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        item = self._items[index.row()]
        column = index.column()

        if role == Qt.ItemDataRole.DisplayRole:
            return self._display(item, column)
        if role == Qt.ItemDataRole.ToolTipRole:
            return self._tooltip(item, column)
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter) if column == 0 else int(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
        if role == Qt.ItemDataRole.ForegroundRole and column == 3:
            return self._severity_color(item.severity)
        if role == Qt.ItemDataRole.BackgroundRole and column == 3:
            # 带样式表时 QSS 的 color 会盖掉模型的 ForegroundRole（Qt 绘制文本时
            # 从样式表解析颜色），分级改用「单元格淡底」承载 —— 淡底是背景刷子，
            # 样式表不会覆盖它。文字本身仍写着「阻断 / 待裁定 / 提示」，颜色只是辅助。
            return self._severity_soft_color(item.severity)
        if role == SEVERITY_ROLE:
            return item.severity
        if role == Qt.ItemDataRole.FontRole and column == 0:
            return self._numeric_font()
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return COLUMNS[section]
        return None

    # -- 对外接口 --------------------------------------------------------
    def set_items(self, items: list[PendingItem]) -> None:
        """整表替换（换批次时用）。"""

        self.beginResetModel()
        self._items = list(items)
        self.endResetModel()

    def items(self) -> list[PendingItem]:
        return list(self._items)

    def item_at(self, row: int) -> PendingItem | None:
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    def severity_at(self, row: int) -> str:
        item = self.item_at(row)
        return item.severity if item else ""

    # -- 内部实现 --------------------------------------------------------
    @staticmethod
    def _display(item: PendingItem, column: int) -> str:
        return (
            item.order_no,
            item.drug_text,
            item.dose_route,
            item.rule_text,
            item.basis_quote,
            item.action_text,
        )[column]

    @staticmethod
    def _tooltip(item: PendingItem, column: int) -> str:
        if column == 4:
            return f"{item.basis_clause}\n{item.basis_quote}" if item.basis_clause else item.basis_quote
        if column == 5:
            return "展开这一行对应的原始医嘱行与依据条款"
        return ""

    @staticmethod
    def _severity_color(severity: str):
        """分级用语义四色取色；颜色只作辅助，含义由文字承担。"""

        from .theme_loader import tokens

        palette = tokens()["color"]
        key = {
            SEVERITY_BLOCK: "danger",
            SEVERITY_ADJUDICATE: "warning",
            SEVERITY_HINT: "info",
        }.get(severity, "text_muted")
        return palette[key]

    @staticmethod
    def _severity_soft_color(severity: str):
        """分级对应的淡底色（语义四色的 soft 档）。"""

        from .theme_loader import tokens

        palette = tokens()["color"]
        key = {
            SEVERITY_BLOCK: "danger_soft",
            SEVERITY_ADJUDICATE: "warning_soft",
            SEVERITY_HINT: "info_soft",
        }.get(severity, "surface_soft")
        return palette[key]

    @staticmethod
    def _numeric_font():
        from .theme_loader import numeric_font

        from PySide6.QtGui import QFont

        return numeric_font(QFont())
