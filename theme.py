#!/usr/bin/env python3
"""设计令牌的唯一真源 → 生成 theme.qss（QSS 不支持 CSS 变量，故用字典生成）。

用法::

    python theme.py            # 生成 theme.qss 与 tokens.json
    python theme.py --check    # 校验生成物与本文件一致（漂移检查，CI 用）

纪律：
    - 颜色 / 字号 / 间距 / 圆角 / 动效时长只在本文件定义；业务代码一律不写裸值。
    - 允许的例外只有 0、1px（hairline）、100%。
    - 改令牌后必须重新生成 theme.qss，并跑 ``python3 ../cf_ui_ref.py --audit .``。

依据：``uis/UI_BASELINE.md``（令牌先行、一屏一个主角、七态齐备、中文字体栈）。
"""

from __future__ import annotations

import argparse
import json
import string
import sys
from pathlib import Path

try:  # pragma: no cover - CPython 私有 API，各版本位置一致
    from _string import formatter_field_name_split
except ImportError:  # pragma: no cover
    from string import formatter_field_name_split  # type: ignore[attr-defined]

ROOT = Path(__file__).resolve().parent
QSS_PATH = ROOT / "theme.qss"
TOKENS_JSON_PATH = ROOT / "tokens.json"

# ---------------------------------------------------------------------------
# 令牌字典
# ---------------------------------------------------------------------------

TOKENS: dict = {
    # 颜色：中性地基 + 一个主色 + 语义四色（状态专用，不得挪用为装饰）
    "color": {
        "page": "#F7F8F8",          # 页面底
        "surface": "#FFFFFF",       # 卡片底
        "surface_sunken": "#F1F3F4",  # 表头 / 次级面 / 禁用底
        "surface_soft": "#FAFBFB",  # 表格隔行
        "border": "#E3E7EA",        # 分隔线（1px hairline）
        "border_strong": "#CFD6DB",  # 输入框 / 按钮描边
        "text": "#1A1F24",          # 主文字
        "text_muted": "#5B6670",    # 次文字
        "text_placeholder": "#98A2AC",  # 占位文字 / 禁用文字
        "on_primary": "#FFFFFF",    # 主色上的文字
        "primary": "#175CD3",       # 主色（唯一）
        "primary_hover": "#124BB0",
        "primary_pressed": "#0E3D92",
        "primary_soft": "#EAF1FD",  # 主色淡底（选中行 / hover）
        "danger": "#B42318",
        "danger_soft": "#FDECEA",
        "warning": "#B54708",
        "warning_soft": "#FDF3E7",
        "success": "#067647",
        "success_soft": "#E7F6EF",
        "info": "#175CD3",
        "info_soft": "#EAF1FD",
        "focus_ring": "#175CD3",    # 焦点环（与相邻色对比 ≥3:1）
        "tooltip_bg": "#1A1F24",
        "tooltip_text": "#FFFFFF",
        "overlay": "#1A1F24",
    },
    # 字体：中文系统栈，不联网加载
    "font": {
        "family_sans": (
            '-apple-system, BlinkMacSystemFont, "PingFang SC", "HarmonyOS Sans SC", '
            '"Source Han Sans SC", "Noto Sans CJK SC", "Microsoft YaHei", system-ui, sans-serif'
        ),
        "family_mono": 'ui-monospace, "SF Mono", Menlo, Consolas, "Courier New", monospace',
        "size_xs": 12,   # 表头、辅助说明、标签
        "size_sm": 13,   # 表格正文、紧凑列表
        "size_base": 14,  # 正文、表单、按钮
        "size_lg": 16,   # 区块标题
        "size_xl": 20,   # 页面内标题 / 顶部数字
        "weight_regular": 400,
        "weight_medium": 500,
        "weight_semibold": 600,
        "line_height_title": 1.25,
        "line_height_body": 1.5,
        "line_height_table": 1.35,
        "line_height_metric": 1.1,
        # 数值列字形：等宽数字（CSS 契约名；Qt 侧映射为 OpenType tnum 特性）
        "numeric_variant": "tabular-nums",
    },
    # 间距：4 基数、8 主格
    "space": {
        "1": 4,
        "2": 8,
        "3": 12,
        "4": 16,
        "5": 20,
        "6": 24,
        "8": 32,
        "10": 40,
    },
    # 圆角：卡片 / 浮层 / 模态三级
    "radius": {
        "sm": 4,
        "md": 6,
        "lg": 8,
        "pill": 999,
    },
    # 阴影：QSS 不支持 box-shadow，本组令牌供 QGraphicsDropShadowEffect 使用
    "shadow": {
        "card": "0 1px 2px rgba(26, 31, 36, 0.06)",
        "popover": "0 4px 12px rgba(26, 31, 36, 0.12)",
        "modal": "0 12px 32px rgba(26, 31, 36, 0.18)",
    },
    # 动效：只做三处（按钮按下 / 行悬停 / 抽屉进出）
    "duration": {
        "fast": 120,
        "base": 180,
        "panel": 240,
    },
    # 动效降级契约键：跨栈沿用 CSS 媒体特性名，Qt 侧映射为「时长归零」
    "motion_reduced_key": "prefers-reduced-motion",
    # 尺寸：行高 / 表头 / 按钮 / 图标 / 布局
    "size": {
        "row": 36,
        "row_compact": 32,
        "row_click": 44,
        "header": 40,
        "button_sm": 32,
        "button_md": 36,
        "button_lg": 44,
        "icon_sm": 14,
        "icon_md": 16,
        "icon_lg": 20,
        "scrollbar": 10,
        "sidebar": 240,
        "content_max": 1280,
        "page_padding": 24,
    },
    # 控件类名表：theme.qss 必须覆盖到的控件（机检按此表核对 ≥10 类）
    "covered_controls": [
        "QMainWindow",
        "QDialog",
        "QWidget",
        "QFrame",
        "QLabel",
        "QPushButton",
        "QToolButton",
        "QCheckBox",
        "QRadioButton",
        "QLineEdit",
        "QTextEdit",
        "QPlainTextEdit",
        "QComboBox",
        "QSpinBox",
        "QTableView",
        "QHeaderView",
        "QTreeWidget",
        "QListWidget",
        "QTabBar",
        "QToolTip",
        "QScrollBar",
        "QStatusBar",
        "QProgressBar",
        "QGroupBox",
        "QMenu",
        "QSplitter",
    ],
}


# ---------------------------------------------------------------------------
# theme.qss 生成
# ---------------------------------------------------------------------------

_QSS_TEMPLATE = """\
/* theme.qss —— 由 theme.py 自动生成，请勿手改。
 * 令牌真源：theme.py 的 TOKENS；改令牌 → python theme.py → 再跑 cf_ui_ref.py --audit .
 * 约束：uis/UI_BASELINE.md（令牌先行 / 一屏一个主角 / 七态齐备）。
 * 动效降级契约：{motion_reduced_key} —— 由 theme.py render_qss(reduced_motion=True) 把时长归零，
 *   Qt 侧同时关闭 QApplication 的非必要动画（见 docs/DESIGN.md）。
 * 图片资源：{{{{ASSETS}}}} 运行期由 src/inp_review/ui/theme_loader.py 替换为 assets 目录绝对路径。
 */

/* ---------- 基础 ---------- */
QWidget {{
    font-family: {font.family_sans};
    font-size: {font.size_base}px;
    color: {color.text};
}}
QMainWindow, QDialog {{
    background-color: {color.page};
}}
QWidget:disabled {{
    color: {color.text_placeholder};
}}

/* ---------- 卡片 / 面板（QFrame 按 role 分形态） ---------- */
QFrame {{
    background-color: transparent;
    border: none;
}}
QFrame[role="card"] {{
    background-color: {color.surface};
    border: 1px solid {color.border};
    border-radius: {radius.md};
}}
QFrame[role="sunken"] {{
    background-color: {color.surface_sunken};
    border: 1px solid {color.border};
    border-radius: {radius.md};
}}
QFrame[role="drawer"] {{
    background-color: {color.surface};
    border: 1px solid {color.border};
    border-left: 3px solid {color.primary};
    border-radius: {radius.md};
}}
QFrame[role="divider"] {{
    background-color: {color.border};
    border: none;
    max-height: 1px;
}}

/* ---------- 文本层级 ---------- */
QLabel {{
    background: transparent;
}}
QLabel[role="title"] {{
    font-size: {font.size_xl}px;
    font-weight: {font.weight_semibold};
    color: {color.text};
}}
QLabel[role="section"] {{
    font-size: {font.size_lg}px;
    font-weight: {font.weight_semibold};
    color: {color.text};
}}
QLabel[role="metric"] {{
    font-size: {font.size_xl}px;
    font-weight: {font.weight_semibold};
    color: {color.text};
}}
QLabel[role="muted"] {{
    font-size: {font.size_xs}px;
    color: {color.text_muted};
}}
QLabel[role="danger"] {{
    color: {color.danger};
}}
QLabel[role="warning"] {{
    color: {color.warning};
}}
QLabel[role="success"] {{
    color: {color.success};
}}

/* ---------- 按钮 ---------- */
QPushButton {{
    background-color: {color.surface};
    color: {color.text};
    border: 1px solid {color.border_strong};
    border-radius: {radius.md}px;
    padding: 0px {space.3}px;
    min-height: {size.button_md}px;
    font-size: {font.size_base}px;
}}
QPushButton:hover {{
    border-color: {color.primary};
    color: {color.primary};
}}
QPushButton:pressed {{
    background-color: {color.primary_soft};
}}
QPushButton:focus {{
    border: 2px solid {color.focus_ring};
    margin: -1px;
}}
QPushButton:disabled {{
    background-color: {color.surface_sunken};
    color: {color.text_placeholder};
    border-color: {color.border};
}}
QPushButton[variant="primary"] {{
    background-color: {color.primary};
    color: {color.on_primary};
    border-color: {color.primary};
    font-weight: {font.weight_medium};
}}
QPushButton[variant="primary"]:hover {{
    background-color: {color.primary_hover};
    border-color: {color.primary_hover};
    color: {color.on_primary};
}}
QPushButton[variant="primary"]:pressed {{
    background-color: {color.primary_pressed};
    border-color: {color.primary_pressed};
}}
QPushButton[variant="primary"]:disabled {{
    background-color: {color.surface_sunken};
    color: {color.text_placeholder};
    border-color: {color.border};
}}
QPushButton[variant="danger"] {{
    background-color: {color.danger};
    color: {color.on_primary};
    border-color: {color.danger};
}}
QPushButton[variant="danger"]:hover {{
    background-color: {color.danger};
    border-color: {color.danger};
}}
QPushButton[variant="ghost"] {{
    background-color: transparent;
    border-color: transparent;
    color: {color.primary};
}}
QPushButton[variant="ghost"]:hover {{
    background-color: {color.primary_soft};
    color: {color.primary};
}}
QPushButton[variant="ghost"]:disabled {{
    background-color: transparent;
    color: {color.text_placeholder};
}}
QPushButton[variant="subtle"] {{
    background-color: {color.surface_sunken};
    border-color: transparent;
    color: {color.text_muted};
}}
QPushButton[variant="subtle"]:hover {{
    background-color: {color.border};
    color: {color.text};
}}
QPushButton[size="sm"] {{
    min-height: {size.button_sm}px;
    font-size: {font.size_sm}px;
    padding: 0px {space.2}px;
}}
QPushButton[size="lg"] {{
    min-height: {size.button_lg}px;
    font-size: {font.size_base}px;
}}
/* 焦点环：必须排在 variant 规则之后 —— 属性选择器与伪状态同权重时按源码顺序裁决，
   排在前面会被 [variant=...] 覆盖掉，焦点环就不显示了。
   填充态按钮用 on_primary 白环（蓝色实心上蓝环看不见），浅底按钮用主色环。 */
QPushButton[variant="primary"]:focus,
QPushButton[variant="danger"]:focus {{
    border: 2px solid {color.on_primary};
    margin: -1px;
}}
QPushButton[variant="ghost"]:focus,
QPushButton[variant="subtle"]:focus {{
    border: 2px solid {color.focus_ring};
    margin: -1px;
}}
QToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: {radius.sm}px;
    padding: {space.1}px;
}}
QToolButton:hover {{
    background-color: {color.primary_soft};
    border-color: {color.primary_soft};
}}
QToolButton:pressed {{
    background-color: {color.border};
}}
QToolButton:focus {{
    border: 1px solid {color.focus_ring};
}}

/* ---------- 输入 ---------- */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox {{
    background-color: {color.surface};
    color: {color.text};
    border: 1px solid {color.border_strong};
    border-radius: {radius.md}px;
    padding: {space.1}px {space.2}px;
    min-height: {size.button_sm}px;
    selection-background-color: {color.primary};
    selection-color: {color.on_primary};
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus {{
    border: 2px solid {color.focus_ring};
    margin: -1px;
}}
QLineEdit:disabled, QTextEdit:disabled, QPlainTextEdit:disabled, QSpinBox:disabled {{
    background-color: {color.surface_sunken};
    color: {color.text_placeholder};
    border-color: {color.border};
}}
QLineEdit[invalid="true"] {{
    border-color: {color.danger};
}}
QLineEdit[invalid="true"]:focus {{
    border: 2px solid {color.danger};
    margin: -1px;
}}
QComboBox {{
    background-color: {color.surface};
    color: {color.text};
    border: 1px solid {color.border_strong};
    border-radius: {radius.md}px;
    padding: 0px {space.6}px 0px {space.2}px;
    min-height: {size.button_md}px;
}}
QComboBox:hover {{
    border-color: {color.primary};
}}
QComboBox:focus {{
    border: 2px solid {color.focus_ring};
    margin: -1px;
}}
QComboBox:disabled {{
    background-color: {color.surface_sunken};
    color: {color.text_placeholder};
}}
QComboBox::drop-down {{
    border: none;
    width: {space.6}px;
}}
QComboBox::down-arrow {{
    image: url({{{{ASSETS}}}}/ui/arrow-down.svg);
    width: {size.icon_sm}px;
    height: {size.icon_sm}px;
}}
QComboBox QAbstractItemView {{
    background-color: {color.surface};
    border: 1px solid {color.border};
    border-radius: {radius.md}px;
    selection-background-color: {color.primary_soft};
    selection-color: {color.text};
    outline: none;
}}
QSpinBox::up-button, QSpinBox::down-button {{
    width: {size.icon_md}px;
    border: none;
    background: transparent;
}}

/* ---------- 勾选 / 单选 ---------- */
QCheckBox, QRadioButton {{
    spacing: {space.2}px;
    background: transparent;
    color: {color.text};
}}
QCheckBox:focus, QRadioButton:focus {{
    color: {color.primary};
}}
QCheckBox::indicator {{
    width: {size.icon_md}px;
    height: {size.icon_md}px;
    border: 1px solid {color.border_strong};
    border-radius: {radius.sm}px;
    background-color: {color.surface};
}}
QCheckBox::indicator:hover {{
    border-color: {color.primary};
}}
QCheckBox::indicator:checked {{
    background-color: {color.primary};
    border-color: {color.primary};
    image: url({{{{ASSETS}}}}/ui/check-on-primary.svg);
}}
QCheckBox::indicator:disabled {{
    background-color: {color.surface_sunken};
    border-color: {color.border};
}}
QCheckBox::indicator:checked:disabled {{
    background-color: {color.surface_sunken};
    border-color: {color.border_strong};
    image: none;
}}
QRadioButton::indicator {{
    width: {size.icon_md}px;
    height: {size.icon_md}px;
    border: 1px solid {color.border_strong};
    border-radius: {radius.pill}px;
    background-color: {color.surface};
}}
QRadioButton::indicator:checked {{
    background-color: {color.primary};
    border-color: {color.primary};
}}

/* ---------- 表格（核查类产品的主界面） ---------- */
QTableView, QTreeWidget, QListWidget {{
    background-color: {color.surface};
    alternate-background-color: {color.surface_soft};
    border: 1px solid {color.border};
    border-radius: {radius.md}px;
    gridline-color: {color.border};
    color: {color.text};
    font-size: {font.size_sm}px;
    selection-background-color: {color.primary_soft};
    selection-color: {color.text};
    outline: none;
}}
QTableView:focus, QTreeWidget:focus, QListWidget:focus {{
    border: 1px solid {color.focus_ring};
}}
QTableView::item, QTreeWidget::item, QListWidget::item {{
    padding: 0px {space.2}px;
    border: none;
}}
QTableView::item:hover, QTreeWidget::item:hover, QListWidget::item:hover {{
    background-color: {color.primary_soft};
}}
QTableView::item:selected, QTreeWidget::item:selected, QListWidget::item:selected {{
    background-color: {color.primary_soft};
    color: {color.text};
}}
QHeaderView {{
    background-color: {color.surface_sunken};
}}
QHeaderView::section {{
    background-color: {color.surface_sunken};
    color: {color.text_muted};
    border: none;
    border-bottom: 1px solid {color.border};
    border-right: 1px solid {color.border};
    padding: 0px {space.2}px;
    font-size: {font.size_xs}px;
    font-weight: {font.weight_medium};
}}
QHeaderView::section:last {{
    border-right: none;
}}
QTableCornerButton::section {{
    background-color: {color.surface_sunken};
    border: none;
    border-bottom: 1px solid {color.border};
}}

/* ---------- 标签页 ---------- */
QTabBar {{
    background: transparent;
    border-bottom: 1px solid {color.border};
}}
QTabBar::tab {{
    background: transparent;
    color: {color.text_muted};
    border: none;
    border-bottom: 2px solid transparent;
    padding: {space.2}px {space.4}px;
    font-size: {font.size_base}px;
}}
QTabBar::tab:hover {{
    color: {color.text};
}}
QTabBar::tab:selected {{
    color: {color.primary};
    border-bottom: 2px solid {color.primary};
    font-weight: {font.weight_medium};
}}
QTabBar::tab:focus {{
    color: {color.primary};
}}

/* ---------- 提示 / 进度 / 状态栏 ---------- */
QToolTip {{
    background-color: {color.tooltip_bg};
    color: {color.tooltip_text};
    border: none;
    border-radius: {radius.sm}px;
    padding: {space.1}px {space.2}px;
    font-size: {font.size_xs}px;
}}
QProgressBar {{
    background-color: {color.surface_sunken};
    border: 1px solid {color.border};
    border-radius: {radius.sm}px;
    height: {size.button_sm}px;
    text-align: center;
    color: {color.text_muted};
    font-size: {font.size_xs}px;
}}
QProgressBar::chunk {{
    background-color: {color.primary};
    border-radius: {radius.sm}px;
}}
QProgressBar[variant="slim"] {{
    height: {space.2}px;
    border-radius: {radius.sm}px;
}}
QStatusBar {{
    background-color: {color.surface};
    border-top: 1px solid {color.border};
    color: {color.text_muted};
    font-size: {font.size_xs}px;
}}
QStatusBar::item {{
    border: none;
}}

/* ---------- 滚动条 ---------- */
QScrollBar:vertical {{
    background: transparent;
    width: {size.scrollbar}px;
    margin: 0px;
    border: none;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: {size.scrollbar}px;
    margin: 0px;
    border: none;
}}
QScrollBar::handle:vertical {{
    background-color: {color.border_strong};
    border-radius: {radius.sm}px;
    min-height: {space.6}px;
}}
QScrollBar::handle:horizontal {{
    background-color: {color.border_strong};
    border-radius: {radius.sm}px;
    min-width: {space.6}px;
}}
QScrollBar::handle:hover {{
    background-color: {color.text_placeholder};
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0px;
    width: 0px;
    border: none;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent;
}}

/* ---------- 分组 / 菜单 / 分割条 ---------- */
QGroupBox {{
    background-color: {color.surface};
    border: 1px solid {color.border};
    border-radius: {radius.md}px;
    margin-top: {space.3}px;
    padding-top: {space.2}px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: {space.3}px;
    padding: 0px {space.1}px;
    color: {color.text_muted};
    font-size: {font.size_xs}px;
}}
QMenu {{
    background-color: {color.surface};
    border: 1px solid {color.border};
    border-radius: {radius.md}px;
    padding: {space.1}px;
}}
QMenu::item {{
    padding: {space.1}px {space.6}px {space.1}px {space.3}px;
    border-radius: {radius.sm}px;
    color: {color.text};
}}
QMenu::item:selected {{
    background-color: {color.primary_soft};
    color: {color.primary};
}}
QMenu::item:disabled {{
    color: {color.text_placeholder};
}}
QMenu::separator {{
    height: 1px;
    background-color: {color.border};
    margin: {space.1}px {space.2}px;
}}
QSplitter::handle {{
    background-color: {color.border};
}}
QSplitter::handle:hover {{
    background-color: {color.border_strong};
}}
"""


def render_qss(reduced_motion: bool = False) -> str:
    """渲染 theme.qss 文本。

    ``reduced_motion=True`` 时把动效时长令牌归零（降级契约：只保留状态变化，
    不做位移动画）。QSS 本身不含时长，本函数主要保证生成物与运行时一致。
    """

    tokens = TOKENS
    if reduced_motion:
        tokens = json.loads(json.dumps(TOKENS))
        for key in tokens["duration"]:
            tokens["duration"][key] = 0

    out = _TokenFormatter().vformat(_QSS_TEMPLATE, (), tokens)
    return out


class _TokenFormatter(string.Formatter):
    """支持 ``{color.primary}`` 这种带点的令牌路径（标准 format 只认属性访问）。"""

    def get_field(self, field_name: str, args: tuple, kwargs: dict):
        first, rest = formatter_field_name_split(field_name)
        value = kwargs[first] if first in kwargs else args[0]
        for is_attr, key in rest:
            if isinstance(value, dict):
                value = value[key]
            elif is_attr:
                value = getattr(value, key)
            else:
                value = value[key]
        return value, first


def build_tokens_json() -> str:
    """机器可读的令牌清单（供 ui/theme_loader.py 读取，避免运行期 import 根目录模块）。"""

    payload = {
        "name": "住院药房发药用药合规复核",
        "generator": "theme.py",
        "baseline": "uis/UI_BASELINE.md",
        "tokens": TOKENS,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def generate(check: bool = False) -> int:
    """生成（或校验）theme.qss 与 tokens.json。"""

    qss = render_qss()
    tokens_json = build_tokens_json()

    if check:
        problems = []
        if not QSS_PATH.exists() or QSS_PATH.read_text(encoding="utf-8") != qss:
            problems.append("theme.qss 与 theme.py 不一致，请跑 python theme.py")
        if not TOKENS_JSON_PATH.exists() or TOKENS_JSON_PATH.read_text(encoding="utf-8") != tokens_json:
            problems.append("tokens.json 与 theme.py 不一致，请跑 python theme.py")
        if problems:
            for p in problems:
                print(f"[漂移] {p}", file=sys.stderr)
            return 1
        print(f"令牌一致：{QSS_PATH.name} / {TOKENS_JSON_PATH.name}")
        return 0

    QSS_PATH.write_text(qss, encoding="utf-8")
    TOKENS_JSON_PATH.write_text(tokens_json, encoding="utf-8")
    controls = len(TOKENS["covered_controls"])
    print(f"已生成 {QSS_PATH.name}（{len(qss)} 字符，覆盖 {controls} 类控件）与 {TOKENS_JSON_PATH.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成 theme.qss 与 tokens.json")
    parser.add_argument("--check", action="store_true", help="只校验生成物是否与本文件一致")
    args = parser.parse_args(argv)
    return generate(check=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
