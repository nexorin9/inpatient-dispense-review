"""T33 托盘常驻 + 心跳 + 批次调度测试（无头控制器，不依赖 Qt 事件循环）。"""

from __future__ import annotations

from inp_review.ui.tray import TrayController


def test_heartbeat_log():
    c = TrayController(pull_fn=lambda: ["O1"])
    e = c.heartbeat(now=1000)
    assert e.status == "常驻中"
    assert c.events and c.events[-1].at == 1000


def test_auto_pull_on_schedule():
    state = {"n": 0}

    def pull():
        state["n"] += 1
        return [f"O{state['n']}"]

    c = TrayController(pull_fn=pull, interval_seconds=10, heartbeat_seconds=5)
    c.pull_once(now=0)
    assert c.scheduled_tick(now=1) is None  # 未到周期
    result = c.scheduled_tick(now=11)  # 到周期，自动拉取
    assert result is not None and state["n"] == 2


def test_failure_keeps_last_batch_and_explicit_error():
    state = {"fail": False}

    def pull():
        if state["fail"]:
            raise RuntimeError("连接失败")
        return ["O1", "O2"]

    c = TrayController(pull_fn=pull)
    batch, err = c.pull_once(now=0)
    assert batch == ["O1", "O2"] and err == ""
    state["fail"] = True
    batch2, err2 = c.pull_once(now=10)
    assert batch2 == ["O1", "O2"], "失败保留上次批次"
    assert err2 and "连接失败" in err2, "显式报错"


def test_empty_pull_not_pretend_no_orders():
    c = TrayController(pull_fn=lambda: [])
    batch, err = c.pull_once(now=0)
    assert batch == [] and "今天没医嘱" in err


def test_menu_and_exit_confirmation():
    c = TrayController(pull_fn=lambda: ["O1"])
    assert c.menu_items() == ["打开主屏", "立即拉取一次", "导出当前批次清单", "退出"]
    assert c.confirm_exit_with_pending(0) is True
    assert c.confirm_exit_with_pending(3) is False
