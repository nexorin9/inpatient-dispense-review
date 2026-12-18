"""托盘常驻 + 心跳 + 批次调度。

交付形态是桌面常驻小工具：药师关掉主窗口不等于工具停止。
批次到达即拉取是产品常态。取数失败时保留上次批次状态并显式报错，
不得显示空清单冒充「今天没医嘱」。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

HEARTBEAT_KEY = "heartbeat"
PULL_KEY = "batch_pull"


@dataclass
class HeartbeatEvent:
    at: float
    status: str
    detail: str = ""


@dataclass
class TrayController:
    """托盘控制器：不依赖 Qt 的部分（心跳 / 调度 / 失败保留状态）可无头测试。

    Qt QSystemTrayIcon 由 bind_tray() 可选绑定；无 Qt 环境下本控制器照常工作。
    """

    pull_fn: Callable[[], list[object]]
    interval_seconds: float = 60.0
    heartbeat_seconds: float = 15.0
    events: list[HeartbeatEvent] = field(default_factory=list)
    last_good_batch: list[object] | None = None
    last_error: str = ""
    _last_pull: float = 0.0
    _last_heartbeat: float = 0.0

    def heartbeat(self, now: float | None = None) -> HeartbeatEvent:
        now = time.time() if now is None else now
        status = "错误：" + self.last_error if self.last_error else "常驻中"
        event = HeartbeatEvent(now, status)
        self.events.append(event)
        self._last_heartbeat = now
        return event

    def due_for_pull(self, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        return (now - self._last_pull) >= self.interval_seconds

    def pull_once(self, now: float | None = None) -> tuple[list[object], str]:
        """立即拉取一次；失败保留上次批次状态并显式报错，不返回空清单冒充无医嘱。"""

        now = time.time() if now is None else now
        self._last_pull = now
        try:
            batch = self.pull_fn()
        except Exception as exc:  # noqa: BLE001 - 取数失败统一保留上次状态
            self.last_error = f"{type(exc).__name__}: {exc}"
            return (self.last_good_batch or []), self.last_error
        if not batch:
            self.last_error = "取数返回 0 条：保留上次批次，不显示空清单冒充「今天没医嘱」"
            return (self.last_good_batch or []), self.last_error
        self.last_good_batch = batch
        self.last_error = ""
        return batch, ""

    def scheduled_tick(self, now: float | None = None) -> tuple[list[object], str] | None:
        """调度周期到达即拉取；否则只心跳。"""

        now = time.time() if now is None else now
        if (now - self._last_heartbeat) >= self.heartbeat_seconds:
            self.heartbeat(now)
        if self.due_for_pull(now):
            return self.pull_once(now)
        return None

    def menu_items(self) -> list[str]:
        """托盘菜单：打开主屏 / 立即拉取一次 / 导出当前批次清单 / 退出。"""

        return ["打开主屏", "立即拉取一次", "导出当前批次清单", "退出"]

    def confirm_exit_with_pending(self, pending_count: int) -> bool:
        """退出前若有待回写条目则二次确认。"""

        return pending_count == 0  # 无待回写：直接退出；有则调用方弹二次确认框


def bind_system_tray(controller: TrayController, main_window=None):
    """可选绑定 Qt 系统托盘（有 Qt 环境时调用；无头测试不需要）。"""

    from PySide6.QtGui import QAction, QIcon
    from PySide6.QtWidgets import QMenu, QSystemTrayIcon

    tray = QSystemTrayIcon(QIcon(), main_window)
    menu = QMenu()
    for label in controller.menu_items():
        action = QAction(label, menu)
        if label == "立即拉取一次":
            action.triggered.connect(lambda: controller.pull_once())
        menu.addAction(action)
    tray.setContextMenu(menu)
    tray.show()
    return tray
