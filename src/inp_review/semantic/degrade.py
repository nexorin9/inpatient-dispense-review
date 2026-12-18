"""降级与重试：模型不可达时的确定性兜底。

降级路径固定：退避重试 ≤2 次 → 顶部显式降级条 → 只跑确定性弱核 →
语义条目标「模型不可用，未判定」。不省略、不当合规。

401/403 → 显式报凭据无效且不重试；429/5xx → 退避重试后同上降级；
schema 校验失败 → 该批判「模型不可用」。
降级不得推进任何业务状态：批次状态、条目确认状态、写回请求均不得变化。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from .gateway import GatewayError, GatewayResult, ModelGateway

NON_RETRYABLE = {"credential", "schema"}
RETRYABLE = {"retryable", "timeout", "connect"}


@dataclass
class DegradeState:
    """一次降级的可见状态（药师必须能看到、能读懂）。"""

    degraded: bool = False
    banner: str = ""
    attempts: int = 0
    error_kind: str = ""
    semantic_status: str = ""

    def as_dict(self):
        return dict(degraded=self.degraded, banner=self.banner, attempts=self.attempts,
                    error_kind=self.error_kind, semantic_status=self.semantic_status)

    @property
    def writeback_count(self) -> int:
        """降级路径下写回请求数为 0（状态不推进）。"""

        return 0


def complete_with_degrade(
    gateway: ModelGateway, prompt: str, *, system: str = "",
    max_retries: int = 2, backoff: float = 0.0,
) -> tuple[GatewayResult | None, DegradeState]:
    """带降级的模型调用。返回 (结果或 None, 降级状态)。"""

    state = DegradeState()
    last_error: GatewayError | None = None
    for attempt in range(max_retries + 1):
        state.attempts = attempt + 1
        try:
            result = gateway.complete_json(prompt, system=system)
            return result, state
        except GatewayError as exc:
            last_error = exc
            state.error_kind = exc.kind
            if exc.kind in NON_RETRYABLE:
                break
            if exc.kind not in RETRYABLE:
                break
            if attempt < max_retries and backoff:
                time.sleep(backoff * (2 ** attempt))
    state.degraded = True
    state.semantic_status = "模型不可用，未判定"
    if last_error and last_error.kind == "credential":
        state.banner = "凭据无效（401/403），未重试；本批只跑了规则层，语义类未判定。"
    elif last_error and last_error.kind == "schema":
        state.banner = "模型输出不符合结构化约定；本批判「模型不可用」，只跑规则层，语义类未判定。"
    else:
        state.banner = f"模型不可达（{last_error.kind if last_error else '未知'}），本批只跑了确定性规则层，语义类未判定，不默认为合规。"
    return None, state
