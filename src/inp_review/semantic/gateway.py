"""ModelGateway：单一 OpenAI-compatible 协议 + 配置化 + 结构化输出 + 可审计调用元数据。

ai_role = core。业务层只经 ModelGateway.complete_json(...) 调用，不 import 任何厂商 SDK；
协议只选 OpenAI-compatible 一种，院方自建端点与云服务共用同一配置面
（base_url / api_key / model / timeout 全部环境变量）。

模型输出永远只是「待确认条目」，不得推进状态、不得写回（见 review/confirm.py）。
结构化输出 schema 校验失败 ⇒ 该批判「模型不可用」，不用宽松解析兜底。
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import httpx

# 结构化输出 schema（顶层 + verdict 条目必填字段）
VERDICT_FIELDS = ("order_no", "rule_id", "layer", "verdict", "basis_clause", "basis_quote", "confidence")
TOPLEVEL_FIELDS = ("verdicts", "undecidable", "notes")


class GatewayError(Exception):
    """模型网关失败（可区分超时 / 凭据 / 限流 / 服务端 / schema）。"""

    def __init__(self, kind: str, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.status = status


@dataclass
class CallMetadata:
    """可审计调用元数据：只落 hash 与元数据，不落原文。"""

    request_id: str
    timestamp: float
    model: str
    endpoint: str
    latency_ms: int
    tokens_in: int
    tokens_out: int
    input_hash: str
    output_hash: str
    schema_ok: bool
    error_code: str = ""
    degraded: bool = False

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass
class GatewayResult:
    data: dict[str, Any]
    metadata: CallMetadata


class ModelGateway:
    """OpenAI-compatible 单一协议网关。"""

    def __init__(
        self, *, base_url: str | None = None, api_key: str | None = None,
        model: str | None = None, timeout: float | None = None,
        transport: httpx.BaseTransport | None = None,
        metadata_path: str | Path | None = None,
    ) -> None:
        self.base_url = (base_url if base_url is not None else os.environ.get("LLM_BASE_URL", "")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("LLM_API_KEY", "")
        self.model = model if model is not None else os.environ.get("LLM_MODEL", "")
        try:
            self.timeout = float(timeout if timeout is not None else os.environ.get("LLM_TIMEOUT_SECONDS", "30"))
        except ValueError:
            self.timeout = 30.0
        self._transport = transport
        self.metadata_path = Path(metadata_path) if metadata_path else None
        self.last_metadata: CallMetadata | None = None

    def _endpoint(self) -> str:
        return f"{self.base_url}/v1/chat/completions"

    @staticmethod
    def validate_schema(data: Any) -> bool:
        """严格校验结构化输出；缺字段 / 类型不符 / 条款号为空 → 不通过。"""

        if not isinstance(data, dict):
            return False
        if not all(k in data for k in TOPLEVEL_FIELDS):
            return False
        if not isinstance(data["verdicts"], list) or not isinstance(data["undecidable"], list):
            return False
        for item in data["verdicts"]:
            if not isinstance(item, dict) or not all(k in item for k in VERDICT_FIELDS):
                return False
            if not str(item.get("basis_clause", "")).strip():
                return False
            try:
                float(item.get("confidence", 0))
            except (TypeError, ValueError):
                return False
        return True

    def complete_json(self, prompt: str, *, system: str = "") -> GatewayResult:
        """调用模型并要求 JSON 输出；schema 不符抛 GatewayError('schema')。"""

        request_id = uuid.uuid4().hex
        endpoint = self._endpoint()
        input_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:24]
        started = time.time()
        status: int | None = None
        error_code = ""
        degraded = False
        tokens_in = tokens_out = 0
        output_hash = ""
        schema_ok = False
        try:
            payload = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0,
            }
            headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
            kwargs: dict[str, Any] = {"headers": headers, "timeout": self.timeout}
            if self._transport is not None:
                kwargs["transport"] = self._transport
            with httpx.Client(**kwargs) as client:
                response = client.post(endpoint, json=payload)
            status = response.status_code
            if status in (401, 403):
                raise GatewayError("credential", f"凭据无效（HTTP {status}），不重试", status=status)
            if status == 429 or status >= 500:
                raise GatewayError("retryable", f"服务端/限流错误（HTTP {status}）", status=status)
            if status >= 400:
                raise GatewayError("http", f"HTTP {status}", status=status)
            data = response.json()
            tokens_in = int(data.get("usage", {}).get("prompt_tokens", 0) or 0)
            tokens_out = int(data.get("usage", {}).get("completion_tokens", 0) or 0)
            content = data["choices"][0]["message"]["content"]
            output_hash = hashlib.sha256(str(content).encode("utf-8")).hexdigest()[:24]
            parsed = json.loads(content)
            schema_ok = self.validate_schema(parsed)
            if not schema_ok:
                raise GatewayError("schema", "模型输出 schema 不符，判定该批「模型不可用」，不宽松解析")
            result_data = parsed
        except GatewayError as exc:
            error_code = exc.kind
            degraded = exc.kind != "schema"
            raise
        except httpx.TimeoutException as exc:
            error_code = "timeout"
            degraded = True
            raise GatewayError("timeout", f"请求超时（>{self.timeout}s）") from exc
        except httpx.TransportError as exc:
            error_code = "connect"
            degraded = True
            raise GatewayError("connect", f"连接失败：{type(exc).__name__}") from exc
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            error_code = "schema"
            raise GatewayError("schema", f"输出解析失败：{type(exc).__name__}") from exc
        finally:
            metadata = CallMetadata(
                request_id=request_id, timestamp=started, model=self.model, endpoint=endpoint,
                latency_ms=int((time.time() - started) * 1000), tokens_in=tokens_in,
                tokens_out=tokens_out, input_hash=input_hash, output_hash=output_hash,
                schema_ok=schema_ok, error_code=error_code, degraded=degraded,
            )
            self.last_metadata = metadata
            self._append_metadata(metadata)

        return GatewayResult(data=result_data, metadata=metadata)

    def _append_metadata(self, metadata: CallMetadata) -> None:
        if self.metadata_path is None:
            return
        self.metadata_path.parent.mkdir(parents=True, exist_ok=True)
        with self.metadata_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(metadata.as_dict(), ensure_ascii=False) + "\n")


VALID_SCHEMAS = {"verdicts": VERDICT_FIELDS, "top-level": TOPLEVEL_FIELDS}
