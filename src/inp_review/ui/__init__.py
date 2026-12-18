"""桌面交付面：主屏、抽屉、托盘、七态。

本包内的模块都依赖 PySide6；CLI（``python -m inp_review slice``）不导入本包，
因此未装 PySide6 的机器仍可跑判定与导出。
"""

from __future__ import annotations

__all__ = [
    "theme_loader",
    "icons",
    "table_model",
    "delegates",
    "states",
    "drawer",
    "skeleton",
]
