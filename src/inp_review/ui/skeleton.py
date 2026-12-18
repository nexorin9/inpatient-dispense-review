"""主屏视觉骨架（灰度态）。

一屏一个主角：**待确认核查表占 2/3 主位**，已确认栏退到右侧 1/3；
顶部三个大数字（待确认 / 已回写 / 一致率）做状态锚点，底部一条对拍行。

本模块**不接任何业务逻辑**：条目由外部灌进来，界面不判断什么该显示、
不去取数、不碰判定内核与取数适配层。样式全部来自 ``theme.qss``（令牌真源
是项目根的 ``theme.py``），代码里不写裸色值与裸字号。
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from .drawer import RowDrawer
from .delegates import SeverityDelegate
from .states import UIState, empty_state_panel, error_state_panel, loading_state_panel
from .table_model import ConfirmedItem, PendingItem, PendingTableModel


class MetricCard(QFrame):
    """顶部大数字卡片：标题 + 数值 + 一句说明。"""

    def __init__(self, title: str, value: str = "—", hint: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setProperty("role", "card")

        from .theme_loader import tokens

        space = tokens()["space"]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(space["4"], space["3"], space["4"], space["3"])
        layout.setSpacing(space["1"])

        self._title = QLabel(title)
        self._title.setProperty("role", "muted")
        layout.addWidget(self._title)

        self._value = QLabel(value)
        self._value.setProperty("role", "metric")
        layout.addWidget(self._value)

        self._hint = QLabel(hint)
        self._hint.setProperty("role", "muted")
        layout.addWidget(self._hint)

    def set_value(self, value: str, hint: str | None = None) -> None:
        self._value.setText(value)
        if hint is not None:
            self._hint.setText(hint)


class ParityBar(QFrame):
    """底部对拍行：压缩 vs 不压缩的待确认条目集合一致率。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setProperty("role", "card")

        from .theme_loader import tokens

        space = tokens()["space"]

        layout = QHBoxLayout(self)
        layout.setContentsMargins(space["4"], space["3"], space["4"], space["3"])
        layout.setSpacing(space["3"])

        title = QLabel("压缩 vs 不压缩 · 待确认条目集合一致率")
        title.setProperty("role", "section")
        layout.addWidget(title)

        self._bar = QProgressBar()
        self._bar.setProperty("variant", "slim")
        self._bar.setTextVisible(False)
        self._bar.setRange(0, 100)
        self._bar.setValue(0)
        self._bar.setMaximumWidth(220)
        layout.addWidget(self._bar)

        self._value = QLabel("—")
        self._value.setProperty("role", "metric")
        layout.addWidget(self._value)

        self._note = QLabel("对拍闸门未运行时显示「—」；低于门槛不出清单。")
        self._note.setProperty("role", "muted")
        layout.addWidget(self._note, 1)

    def set_parity(self, ratio: float | None, note: str = "") -> None:
        if ratio is None:
            self._bar.setValue(0)
            self._value.setText("—")
        else:
            percent = max(0, min(100, int(round(ratio * 100))))
            self._bar.setValue(percent)
            self._value.setText(f"{percent}%")
        if note:
            self._note.setText(note)


class MainScreen(QMainWindow):
    """主屏骨架。

    对外只暴露「灌数据」与「切状态」两类接口：界面自己不做任何判断。
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("住院药房发药用药合规复核")
        self.setMinimumSize(1180, 720)

        from .theme_loader import tokens

        space = tokens()["space"]

        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(space["6"], space["5"], space["6"], space["5"])
        root.setSpacing(space["4"])
        self.setCentralWidget(page)

        root.addLayout(self._build_header())
        root.addLayout(self._build_metrics())
        root.addWidget(self._build_body(), 1)
        root.addWidget(self._build_parity())

        status = QStatusBar()
        status.showMessage("批次 <BATCH-0000> · 目录版本 —— · 判定耗时 —— · 一致率 ——")
        self.setStatusBar(status)
        self._status = status

    # -- 版面 ------------------------------------------------------------
    def _build_header(self) -> QHBoxLayout:
        from .theme_loader import tokens

        space = tokens()["space"]

        row = QHBoxLayout()
        row.setSpacing(space["3"])

        titles = QVBoxLayout()
        titles.setSpacing(space["1"])
        title = QLabel("发药前待确认清单")
        title.setProperty("role", "title")
        titles.addWidget(title)
        subtitle = QLabel("住院药房 · 当批待发药住院医嘱的合规复核")
        subtitle.setProperty("role", "muted")
        titles.addWidget(subtitle)
        row.addLayout(titles)
        row.addStretch(1)

        # 一屏一个主角：只有「确认并写回」是 primary，其余退到 ghost
        self.btn_writeback = QPushButton("确认并写回")
        self.btn_writeback.setProperty("variant", "primary")
        row.addWidget(self.btn_writeback)

        self.btn_export = QPushButton("导出清单")
        self.btn_export.setProperty("variant", "ghost")
        row.addWidget(self.btn_export)

        self.btn_refresh = QPushButton("重新拉取")
        self.btn_refresh.setProperty("variant", "ghost")
        row.addWidget(self.btn_refresh)

        return row

    def _build_metrics(self) -> QHBoxLayout:
        from .theme_loader import tokens

        space = tokens()["space"]

        row = QHBoxLayout()
        row.setSpacing(space["3"])
        self.metric_pending = MetricCard("待确认", "—", "需要药师逐条确认")
        self.metric_written = MetricCard("已回写", "—", "已取得回执号")
        self.metric_parity = MetricCard("一致率", "—", "压缩 vs 不压缩")
        for card in (self.metric_pending, self.metric_written, self.metric_parity):
            row.addWidget(card, 1)
        return row

    def _build_body(self) -> QSplitter:
        from .theme_loader import tokens

        space = tokens()["space"]

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(1)

        splitter.addWidget(self._build_pending_column())
        splitter.addWidget(self._build_confirmed_column())
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([880, 440])
        return splitter

    def _build_pending_column(self) -> QWidget:
        from .theme_loader import tokens

        space = tokens()["space"]

        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(space["2"])

        self.section_pending = QLabel("待确认（0）")
        self.section_pending.setProperty("role", "section")
        layout.addWidget(self.section_pending)

        self._stack = QStackedWidget()
        layout.addWidget(self._stack, 1)

        # 页 0：核查表
        table_page = QWidget()
        table_layout = QVBoxLayout(table_page)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.setSpacing(space["2"])

        self.model = PendingTableModel()
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setItemDelegate(SeverityDelegate(self.table))
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        header = self.table.horizontalHeader()
        header.setFixedHeight(40)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(5, 110)
        table_layout.addWidget(self.table, 1)

        self.drawer = RowDrawer()
        table_layout.addWidget(self.drawer)

        self._stack.addWidget(table_page)

        # 页 1–3：加载 / 空 / 错
        # 骨架占位进度（真实进度由批次运行时灌入）
        self.loading_page = loading_state_panel(done=412, total=812)
        self.empty_page = empty_state_panel()
        self.error_page = error_state_panel(
            "取数失败：HIS 接口未连通",
            "本批未更新，界面仍显示上一批次的内容。连续失败会记入批次摘要，不会把空清单当成「今天没医嘱」。",
        )
        self._stack.addWidget(self.loading_page)
        self._stack.addWidget(self.empty_page)
        self._stack.addWidget(self.error_page)
        self._stack.setCurrentIndex(0)

        self.table.selectionModel().selectionChanged.connect(self._on_selection_changed)
        return column

    def _build_confirmed_column(self) -> QWidget:
        from .theme_loader import tokens

        space = tokens()["space"]

        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(space["2"])

        self.section_confirmed = QLabel("已确认（0）")
        self.section_confirmed.setProperty("role", "section")
        layout.addWidget(self.section_confirmed)

        self.confirmed_list = QListWidget()
        self.confirmed_list.setAlternatingRowColors(True)
        self.confirmed_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.confirmed_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        layout.addWidget(self.confirmed_list, 2)

        summary_title = QLabel("批次摘要")
        summary_title.setProperty("role", "section")
        layout.addWidget(summary_title)

        summary = QFrame()
        summary.setProperty("role", "sunken")
        summary_layout = QVBoxLayout(summary)
        summary_layout.setContentsMargins(space["4"], space["3"], space["4"], space["3"])
        summary_layout.setSpacing(space["1"])
        self._summary_labels: dict[str, QLabel] = {}
        for key, caption in (
            ("input_rows", "输入行数"),
            ("gated_out_rows", "门控跳过"),
            ("hit_count", "命中"),
            ("undecidable_count", "不可判定"),
            ("catalog_version", "目录版本"),
        ):
            row = QHBoxLayout()
            name = QLabel(caption)
            name.setProperty("role", "muted")
            row.addWidget(name)
            value = QLabel("—")
            value.setProperty("role", "muted")
            row.addStretch(1)
            row.addWidget(value)
            self._summary_labels[key] = value
            summary_layout.addLayout(row)
        layout.addWidget(summary)

        return column

    def _build_parity(self) -> ParityBar:
        self.parity = ParityBar()
        return self.parity

    # -- 对外接口 --------------------------------------------------------
    def set_pending_items(self, items: list[PendingItem]) -> None:
        self.model.set_items(items)
        self.section_pending.setText(f"待确认（{len(items)}）")
        self.metric_pending.set_value(str(len(items)))

    def set_confirmed_items(self, items: list[ConfirmedItem]) -> None:
        from PySide6.QtGui import QIcon

        from .icons import render_pixmap
        from .theme_loader import tokens

        color = tokens()["color"]["success"]
        self.confirmed_list.clear()
        for item in items:
            entry = QListWidgetItem()
            receipt = f" · 回执 {item.receipt_no}" if item.receipt_no else ""
            entry.setText(f"{item.order_no} {item.drug_text}{receipt}")
            entry.setIcon(QIcon(render_pixmap("circle-check", 16, color)))
            self.confirmed_list.addItem(entry)
        self.section_confirmed.setText(f"已确认（{len(items)}）")
        self.metric_written.set_value(str(len(items)))

    def set_metrics(self, written_back: int | None = None, parity: float | None = None) -> None:
        if written_back is not None:
            self.metric_written.set_value(str(written_back))
        if parity is not None:
            self.metric_parity.set_value(f"{int(round(parity * 100))}%")
            self.parity.set_parity(parity)

    def set_batch_summary(self, values: dict[str, object]) -> None:
        for key, label in self._summary_labels.items():
            if key in values:
                label.setText(str(values[key]))

    def set_state(self, state: UIState) -> None:
        """切行为态：默认 / 加载 / 空 / 错。"""

        index = {
            UIState.DEFAULT: 0,
            UIState.LOADING: 1,
            UIState.EMPTY: 2,
            UIState.ERROR: 3,
        }.get(state, 0)
        self._stack.setCurrentIndex(index)

    def set_status(self, text: str) -> None:
        self._status.showMessage(text)

    # -- 内部 ------------------------------------------------------------
    def _on_selection_changed(self, *_args) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            self.drawer.show_item(None)
            return
        self.drawer.show_item(self.model.item_at(rows[0].row()))


# ---------------------------------------------------------------------------
# 骨架占位数据（脱敏占位符，非真实院内数据；正式数据由后续任务从取数层灌入）
# ---------------------------------------------------------------------------

SKELETON_PENDING: list[PendingItem] = [
    PendingItem(
        order_no="<ORDER-0001>",
        drug_text="哌替啶 50mg × 1 支",
        dose_route="50mg 肌注 q6h",
        rule_text="阻断 · R1 麻醉药品逐日开具",
        basis_quote="住院麻醉药品每张处方为 1 日常用量，本行开具 2 日常量",
        severity="阻断",
        raw_row="<ENCOUNTER-0001> | <ORDER-0001> | <DRUG-0007> | 哌替啶 50mg | 50mg | 支 | 肌注 | 2 | 支 | 2 | q6h | 2026-11-18 09:12 | <DOCTOR-0031> | <WARD-02>",
        basis_clause="《处方管理办法》（卫生部令第53号）第二十五条",
        row_no=7,
    ),
    PendingItem(
        order_no="<ORDER-0002>",
        drug_text="头孢曲松 1g × 3 支",
        dose_route="1g 静滴 qd",
        rule_text="阻断 · R4 抗菌药物分级授权",
        basis_quote="该病区目录版本中没有特殊使用级授权记录",
        severity="阻断",
        raw_row="<ENCOUNTER-0002> | <ORDER-0002> | <DRUG-0011> | 头孢曲松 1g | 1g | 支 | 静滴 | 3 | 支 | 3 | qd | 2026-11-18 09:20 | <DOCTOR-0018> | <WARD-05>",
        basis_clause="《抗菌药物临床应用管理办法》（国卫医发〔2018〕8号）十六",
        row_no=8,
    ),
    PendingItem(
        order_no="<ORDER-0003>",
        drug_text="地西泮 5mg × 10 片",
        dose_route="5mg 口服 qn",
        rule_text="待裁定 · R5 处方权名录",
        basis_quote="开单医师不在麻醉与第一类精神药品处方权名录内",
        severity="待裁定",
        raw_row="<ENCOUNTER-0003> | <ORDER-0003> | <DRUG-0021> | 地西泮 5mg | 5mg | 片 | 口服 | 10 | 片 | 3 | qn | 2026-11-18 09:31 | <DOCTOR-0077> | <WARD-01>",
        basis_clause="《处方管理办法》（卫生部令第53号）第八条",
        row_no=9,
    ),
    PendingItem(
        order_no="<ORDER-0004>",
        drug_text="青霉素钠 80 万 × 4 支",
        dose_route="80 万 U 静滴 qd",
        rule_text="提示 · R8 皮试要求",
        basis_quote="医嘱未带皮试结果字段，目录标记为需皮试",
        severity="提示",
        raw_row="<ENCOUNTER-0004> | <ORDER-0004> | <DRUG-0034> | 青霉素钠 80万 | 80 | 万U | 静滴 | 4 | 支 | 4 | qd | 2026-11-18 09:44 | <DOCTOR-0022> | <WARD-03>",
        basis_clause="《处方审核规范》（国卫办医发〔2018〕14号）第四条",
        row_no=10,
    ),
    PendingItem(
        order_no="<ORDER-0005>",
        drug_text="吗啡注射液 10mg × 1 支",
        dose_route="10mg 皮下注射 q12h",
        rule_text="阻断 · R1 麻醉药品逐日开具",
        basis_quote="住院麻醉药品每张处方为 1 日常用量，本行开具 3 日常量",
        severity="阻断",
        raw_row="<ENCOUNTER-0005> | <ORDER-0005> | <DRUG-0009> | 吗啡注射液 10mg | 10mg | 支 | 皮下注射 | 3 | 支 | 3 | q12h | 2026-11-18 09:51 | <DOCTOR-0031> | <WARD-02>",
        basis_clause="《处方管理办法》（卫生部令第53号）第二十五条",
        row_no=11,
    ),
    PendingItem(
        order_no="<ORDER-0006>",
        drug_text="美罗培南 1g × 6 支",
        dose_route="1g 静滴 q8h",
        rule_text="待裁定 · R4 抗菌药物分级授权",
        basis_quote="该病区目录版本中没有特殊使用级授权记录",
        severity="待裁定",
        raw_row="<ENCOUNTER-0006> | <ORDER-0006> | <DRUG-0014> | 美罗培南 1g | 1g | 支 | 静滴 | 6 | 支 | 3 | q8h | 2026-11-18 10:02 | <DOCTOR-0018> | <WARD-05>",
        basis_clause="《抗菌药物临床应用管理办法》（国卫医发〔2018〕8号）十六",
        row_no=12,
    ),
    PendingItem(
        order_no="<ORDER-0007>",
        drug_text="阿奇霉素 0.5g × 4 支",
        dose_route="0.5g 静滴 qd",
        rule_text="阻断 · R4 抗菌药物分级授权",
        basis_quote="限制使用级抗菌药物在该病区无授权记录",
        severity="阻断",
        raw_row="<ENCOUNTER-0007> | <ORDER-0007> | <DRUG-0018> | 阿奇霉素 0.5g | 0.5g | 支 | 静滴 | 4 | 支 | 4 | qd | 2026-11-18 10:08 | <DOCTOR-0018> | <WARD-05>",
        basis_clause="《抗菌药物临床应用管理办法》（国卫医发〔2018〕8号）十六",
        row_no=13,
    ),
    PendingItem(
        order_no="<ORDER-0008>",
        drug_text="艾司唑仑 1mg × 14 片",
        dose_route="1mg 口服 qn",
        rule_text="待裁定 · R5 处方权名录",
        basis_quote="开单医师的第二类精神药品处方权已过有效期",
        severity="待裁定",
        raw_row="<ENCOUNTER-0008> | <ORDER-0008> | <DRUG-0026> | 艾司唑仑 1mg | 1mg | 片 | 口服 | 14 | 片 | 14 | qn | 2026-11-18 10:15 | <DOCTOR-0077> | <WARD-01>",
        basis_clause="《处方管理办法》（卫生部令第53号）第八条",
        row_no=14,
    ),
    PendingItem(
        order_no="<ORDER-0009>",
        drug_text="地西泮 5mg × 10 片",
        dose_route="5mg 口服 qn",
        rule_text="阻断 · R9 重复给药",
        basis_quote="同一住院号同药品同规格同途径在 24 小时窗口内重复开具 2 次",
        severity="阻断",
        raw_row="<ENCOUNTER-0009> | <ORDER-0009> | <DRUG-0021> | 地西泮 5mg | 5mg | 片 | 口服 | 10 | 片 | 3 | qn | 2026-11-18 10:21 | <DOCTOR-0044> | <WARD-01>",
        basis_clause="《处方审核规则体系》（院内本）§1 适宜性审核 第 5 项",
        row_no=15,
    ),
    PendingItem(
        order_no="<ORDER-0010>",
        drug_text="泮托拉唑 40mg × 6 支",
        dose_route="40mg 静滴 qd",
        rule_text="提示 · R7 用法用量表述",
        basis_quote="用法栏写「遵医嘱」，不符合用量表述要求",
        severity="提示",
        raw_row="<ENCOUNTER-0010> | <ORDER-0010> | <DRUG-0030> | 泮托拉唑 40mg | 40mg | 支 | 静滴 | 6 | 支 | 6 | qd | 2026-11-18 10:29 | <DOCTOR-0022> | <WARD-03>",
        basis_clause="《处方审核规则体系》（院内本）§1 规范性审核",
        row_no=16,
    ),
    PendingItem(
        order_no="<ORDER-0011>",
        drug_text="万古霉素 1g × 8 支",
        dose_route="1g 静滴 q12h",
        rule_text="阻断 · R12 超常处方",
        basis_quote="同一住院号 7 日窗口内累计 6 次，超过院内超常处方阈值",
        severity="阻断",
        raw_row="<ENCOUNTER-0011> | <ORDER-0011> | <DRUG-0041> | 万古霉素 1g | 1g | 支 | 静滴 | 8 | 支 | 4 | q12h | 2026-11-18 10:36 | <DOCTOR-0018> | <WARD-05>",
        basis_clause="《处方管理办法》（卫生部令第53号）第四十五条",
        row_no=17,
    ),
    PendingItem(
        order_no="<ORDER-0012>",
        drug_text="氨甲环酸 0.1g × 6 支",
        dose_route="0.1g 静滴 qd",
        rule_text="提示 · R3 专册登记",
        basis_quote="该药品在本批登记行里缺少数量与日期字段",
        severity="提示",
        raw_row="<ENCOUNTER-0012> | <ORDER-0012> | <DRUG-0052> | 氨甲环酸 0.1g | 0.1g | 支 | 静滴 | 6 | 支 | 6 | qd | 2026-11-18 10:44 | <DOCTOR-0055> | <WARD-04>",
        basis_clause="《处方管理办法》（卫生部令第53号）第五十一条",
        row_no=18,
    ),
]

SKELETON_CONFIRMED: list[ConfirmedItem] = [
    ConfirmedItem(order_no="<ORDER-0101>", drug_text="泮托拉唑 40mg × 6 支", receipt_no="<RECEIPT-8841>", confirmed_at="2026-11-18 10:02"),
    ConfirmedItem(order_no="<ORDER-0102>", drug_text="低分子肝素钙 4100IU × 2 支", receipt_no="<RECEIPT-8842>", confirmed_at="2026-11-18 10:05"),
    ConfirmedItem(order_no="<ORDER-0103>", drug_text="布地奈德 2mg × 3 支", receipt_no="<RECEIPT-8843>", confirmed_at="2026-11-18 10:09"),
]
