"""主题装载：把 theme.qss 应用到 QApplication，并提供字体 / 动效 / 令牌读取。

令牌真源是项目根的 ``theme.py``（生成本文件加载的 ``theme.qss`` 与 ``tokens.json``）。
本模块只做「装载 + 运行时适配」，不定义任何颜色或字号。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

# theme.qss 里的资源占位符；运行期替换为 assets 目录的绝对路径
_ASSETS_PLACEHOLDER = "{{ASSETS}}"


def project_root() -> Path:
    """定位项目根（theme.qss / tokens.json / assets 都在那儿）。

    优先顺序：环境变量 ``INP_PROJECT_ROOT`` → 向上找含 pyproject.toml 的目录 →
    包安装位置的上三级（src 布局）。
    """

    env = os.environ.get("INP_PROJECT_ROOT")
    if env:
        return Path(env).expanduser().resolve()

    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return here.parents[3]


def theme_qss_path() -> Path:
    return project_root() / "theme.qss"


def assets_dir() -> Path:
    return project_root() / "assets"


def load_qss() -> str:
    """读 theme.qss 并替换资源占位符。

    找不到 theme.qss 时显式报错，不静默退回 Qt 默认样式（默认样式即「像半成品」）。
    """

    path = theme_qss_path()
    if not path.exists():
        raise FileNotFoundError(
            f"缺少主题文件 {path}；请在项目根执行 `python theme.py` 生成后再启动界面"
        )
    text = path.read_text(encoding="utf-8")
    return text.replace(_ASSETS_PLACEHOLDER, str(assets_dir()))


def tokens() -> dict[str, Any]:
    """读机器可读令牌清单（tokens.json）。"""

    path = project_root() / "tokens.json"
    if not path.exists():
        raise FileNotFoundError(
            f"缺少令牌清单 {path}；请在项目根执行 `python theme.py` 生成后再启动界面"
        )
    return json.loads(path.read_text(encoding="utf-8"))["tokens"]


def apply_theme(app: Any) -> None:
    """把 theme.qss 应用到 QApplication。"""

    app.setStyleSheet(load_qss())


def numeric_font(base_font: Any) -> Any:
    """给字体开启等宽数字（tabular 数字）。

    CSS 契约名为 ``tabular-nums``（见 tokens.json 的 font.numeric_variant），
    Qt 侧映射为 OpenType ``tnum`` 特性；数值列右对齐后数字不再跳字。
    """

    font = base_font
    try:
        from PySide6.QtGui import QFont

        font.setFeature(QFont.Tag("tnum"), 1)
    except Exception:  # noqa: BLE001 - 字体特性不可用时不致命，退回系统默认字形
        pass
    return font


def motion_duration(name: str, reduced_motion: bool = False) -> int:
    """取动效时长（毫秒）。

    降级契约键 ``prefers-reduced-motion`` 为真时全部归零（只保留状态变化，
    不做位移动画）。
    """

    durations = tokens().get("duration", {})
    value = int(durations.get(name, durations.get("base", 180)))
    return 0 if reduced_motion else value


def reduced_motion_enabled() -> bool:
    """是否启用动效降级（环境变量开关，供科室内「减少动态效果」偏好）。"""

    return os.environ.get("INP_REDUCED_MOTION", "").strip().lower() in {"1", "true", "yes", "on"}
