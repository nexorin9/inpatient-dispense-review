"""Lucide SVG 图标装载（QSvgRenderer 运行期着色）。

图标资产在 ``assets/icons/{14,16,20}/``，是 Lucide（ISC）的原始几何，
描边为 ``currentColor``；本模块把它替换成实际颜色后渲染成 QPixmap / QIcon。
禁止用 emoji 当图标。
"""

from __future__ import annotations

from pathlib import Path

from .theme_loader import assets_dir, tokens

ICON_SIZES = (14, 16, 20)


def default_color() -> str:
    """默认描边色取自令牌（``color.text``），代码里不写裸色值。"""

    return tokens()["color"]["text"]


def icons_dir() -> Path:
    return assets_dir() / "icons"


def icon_path(name: str, size: int = 16) -> Path:
    """图标文件路径；不存在时显式报错（不返回空图冒充图标）。"""

    if size not in ICON_SIZES:
        raise ValueError(f"图标尺寸只支持 {ICON_SIZES}，收到 {size}")
    path = icons_dir() / str(size) / f"{name}.svg"
    if not path.exists():
        raise FileNotFoundError(f"缺少图标 {name}（{size}px）：{path}")
    return path


def available_icons() -> list[str]:
    """列出可用图标名（16px 档为准）。"""

    folder = icons_dir() / str(ICON_SIZES[1])
    if not folder.is_dir():
        return []
    return sorted(p.stem for p in folder.glob("*.svg"))


def render_pixmap(name: str, size: int = 16, color: str | None = None, ratio: float = 1.0):
    """把图标渲染成 QPixmap（按 ratio 适配高 DPI）。"""

    color = color or default_color()

    from PySide6.QtCore import QByteArray, QRectF
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer

    svg = icon_path(name, size).read_text(encoding="utf-8")
    svg = svg.replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if not renderer.isValid():
        raise ValueError(f"图标 SVG 无法解析：{name}")

    edge = max(1, int(round(size * ratio)))
    pixmap = QPixmap(edge, edge)
    pixmap.fill(Qt_transparent())
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, edge, edge))
    painter.end()
    return pixmap


def icon(name: str, size: int = 16, color: str | None = None):
    """取一个 QIcon（按钮、菜单、表格单元统一走这里）。"""

    from PySide6.QtGui import QIcon

    return QIcon(render_pixmap(name, size=size, color=color))


def Qt_transparent():
    """Qt 的透明色（延迟导入，保持本模块可在无 Qt 环境被 import）。"""

    from PySide6.QtCore import Qt

    return Qt.GlobalColor.transparent
