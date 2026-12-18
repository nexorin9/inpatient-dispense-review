"""写回重试退避队列：指数退避重试 → 失败队列 → 显式报错，不静默丢。

失败队列可在界面上重投（同幂等键，不产生第二条留痕）；重试耗尽显式报错。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from .his_client import ConfirmedItem, HisWritebackClient, WritebackResult


@dataclass
class FailedItem:
    item: ConfirmedItem
    attempts: int
    last_error: str
    queued_at: float = field(default_factory=time.time)


class RetryQueue:
    """写回重试队列。"""

    def __init__(self, client: HisWritebackClient, *, max_retries: int = 2, backoff: float = 0.0,
                 ledger=None) -> None:
        self.client = client
        self.max_retries = max_retries
        self.backoff = backoff
        self.ledger = ledger
        self.failed: list[FailedItem] = []

    def submit(self, item: ConfirmedItem) -> WritebackResult:
        """一次提交：退避重试 ≤max_retries，仍失败进失败队列并显式报错。"""

        last = WritebackResult(False, "", 0, "E_UNKNOWN")
        for attempt in range(self.max_retries + 1):
            last = self.client.write(item, ledger=self.ledger)
            if last.ok:
                return last
            # 凭据错误不重试；缺回执不重试（写到服务端但没有回执，重投靠幂等键）
            if last.error_code in ("E_CREDENTIAL", "E_UNCONFIRMED", "E_MISSING_FIELD", "E_RECEIPT_MISSING"):
                break
            if attempt < self.max_retries and self.backoff:
                time.sleep(self.backoff * (2 ** attempt))
        self.failed.append(FailedItem(item, self.max_retries + 1, last.error_code or "unknown"))
        return last

    def requeue_failed(self) -> list[WritebackResult]:
        """失败队列重投：同幂等键，不产生第二条留痕。"""

        results = []
        remaining: list[FailedItem] = []
        for failed in self.failed:
            result = self.submit(failed.item)
            results.append(result)
            if not result.ok:
                remaining.append(failed)
        self.failed = remaining
        return results

    def describe_failures(self) -> list[str]:
        """显式报错文本（不静默丢）：只含医嘱号/规则 id/错误码，不含药名住院号。"""

        return [f"{f.item.order_no}/{f.item.rule_id}：{f.last_error}（重试 {f.attempts} 次）" for f in self.failed]
