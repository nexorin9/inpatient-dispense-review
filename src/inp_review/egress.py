"""院内脱敏模式：拒绝一切外发（写回与模型调用都拒），并给可读原因。

科室做培训、演示或数据核对时需要「绝不出网」的运行模式。本产品把这条做成硬开关。
语义复用源仓库 headroom/cli/main.py:195-225 的 OfflineEgressBlocked
（继承 BaseException，不可被普通 except Exception 吞掉）。
"""

from __future__ import annotations

import os


class EgressBlocked(BaseException):
    """外发被拒的中断异常。

    继承 BaseException 而非 Exception —— 不会被 `except Exception` 误吞成「继续跑」。
    """

    def __init__(self, action: str, reason: str = "") -> None:
        self.action = action
        self.reason = reason or (
            "当前处于院内脱敏模式，写回 HIS 与模型调用一律被拒。"
            "关闭脱敏模式需信息科确认网络策略后设置 INP_OFFLINE_MODE=0。"
        )
        super().__init__(f"[{action}] {self.reason}")


def is_offline(*, env: dict[str, str] | None = None, flag: bool | None = None) -> bool:
    """脱敏模式开关：启动参数优先，其次环境变量 INP_OFFLINE_MODE=1。"""

    if flag is not None:
        return flag
    source = env if env is not None else os.environ
    return source.get("INP_OFFLINE_MODE", "0").strip() == "1"


def guard_egress(action: str, *, env: dict[str, str] | None = None, flag: bool | None = None) -> None:
    """任何外发动作前调用：脱敏模式下抛 EgressBlocked（不可被 except Exception 吞）。"""

    if is_offline(env=env, flag=flag):
        raise EgressBlocked(action)


def guard_writeback(*, env=None, flag=None) -> None:
    guard_egress("写回 HIS 药事干预留痕", env=env, flag=flag)


def guard_model_call(*, env=None, flag=None) -> None:
    guard_egress("调用大模型网关", env=env, flag=flag)
