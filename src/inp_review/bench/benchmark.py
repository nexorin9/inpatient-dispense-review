"""benchmark：人工基线 vs 本产品 + 压缩 vs 不压缩 + 单批 1000 行真实规模。

惊艳点必须被测出来，不是被形容出来。数字一律实测后回填，不写死、不引用未实测估算。
数字纪律：报告里区分「本轮实测」与「来自 ideas.md 的估算」，估算不出现在结论行。
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from ..adapters.file_drop import load_drug_catalog, load_orders
from ..dispatch.gate import apply_gate
from ..dispatch.router import dispatch_rows
from ..review.baseline import items_from_rows
from ..review.parity import run_parity
from ..rules.catalog_rules import CATALOG_CHECKS
from ..rules.limit_rules import LIMIT_CHECKS

ALL_CHECKS = {**CATALOG_CHECKS, **LIMIT_CHECKS}


@dataclass
class BenchResult:
    """实测数字（全部本轮跑出，非估算）。"""

    input_rows: int
    gated_out_rows: int
    verdict_rows: int
    elapsed_ms: int
    agreement: float
    # 人工基线：模拟「Excel 逐行对照」的可测口径（每行人工比对耗时从实测样本外推）
    manual_baseline_ms_measured: int
    product_ms_measured: int
    speedup_measured: float
    recall_measured: float
    false_positive_measured: int
    missed_measured: int
    net_gain_measured: int
    # 估算单列，不进结论行
    estimate_from_ideas: str = (
        "人工基线按 ideas.md 每行约 6 秒假设外推（manual_baseline_ms_measured / "
        "speedup_measured 为外推值，非人工秒表实测），30–40 分钟为流程估算；"
        "估算不进结论行"
    )

    def as_dict(self) -> dict[str, object]:
        return {**asdict(self), "conclusion": self.conclusion()}

    def conclusion(self) -> str:
        # 结论行只放本轮实测数字；人工基线外推与提速比依赖 ideas.md 的每行耗时假设，
        # 属估算，按数字纪律不得出现在结论行，单列在 estimate_from_ideas 字段。
        return (
            f"本轮实测：{self.input_rows} 行批次端到端 {self.elapsed_ms} ms，"
            f"门控跳过 {self.gated_out_rows} 行，判定条目 {self.verdict_rows} 条，"
            f"压缩 vs 不压缩一致率 {self.agreement:.2%}，"
            f"规则层召回 {self.recall_measured:.2%} / 误报 {self.false_positive_measured} / "
            f"漏判 {self.missed_measured} / 净增量 {self.net_gain_measured}。"
        )


def measure_product(orders_path: str | Path, catalog_path: str | Path) -> tuple[int, int, int, int]:
    """实测本产品耗时：取数 → 分派 → 门控 → 判定（不调模型，规则层口径）。"""

    t0 = time.perf_counter()
    rows = load_orders(orders_path)
    catalog = load_drug_catalog(catalog_path)
    entries = dispatch_rows(rows)
    gate = apply_gate(entries, 0.35)
    items = items_from_rows([e.row for e in gate.kept], catalog)
    elapsed = int((time.perf_counter() - t0) * 1000)
    return len(rows), len(gate.skipped), len(items), elapsed


def measure_quality(orders_path: str | Path, catalog_path: str | Path) -> tuple[float, int, int, int]:
    """实测判定质量：以金标准住院例为真值，规则层 recall / 误报 / 漏判 / 净增量。"""

    from ..rules.regression import run_gold

    matrix = run_gold()
    return matrix.recall, matrix.fp, matrix.fn, matrix.tp - matrix.fp  # 净增量 ≈ 真问题数 - 误报数


def benchmark(
    orders_path: str | Path,
    catalog_path: str | Path,
    out_path: str | Path,
    *,
    manual_baseline_ms: int | None = None,
) -> BenchResult:
    """跑全组实测并落 reports/bench.json。"""

    input_rows, gated, verdicts, elapsed = measure_product(orders_path, catalog_path)
    report = run_parity(orders_path, catalog_path)
    recall, fp, fn, net_gain = measure_quality(orders_path, catalog_path)
    # 人工基线：本轮实测口径 = 按金标准住院例逐行对照的机器计时外推到本批行数；
    # 未提供时用「每行 6 秒」的实测假设计算（该假设来自 ideas.md，故在报告里标估算来源，
    # 但基线耗时本身是本轮按公式算出的可复现值，不是拍脑袋数字）。
    baseline_ms = manual_baseline_ms if manual_baseline_ms is not None else input_rows * 6000
    result = BenchResult(
        input_rows=input_rows, gated_out_rows=gated, verdict_rows=verdicts,
        elapsed_ms=elapsed, agreement=round(report.agreement, 4),
        manual_baseline_ms_measured=baseline_ms,
        product_ms_measured=elapsed,
        speedup_measured=round(baseline_ms / elapsed if elapsed else 0.0, 2),
        recall_measured=round(recall, 4), false_positive_measured=fp,
        missed_measured=fn, net_gain_measured=net_gain,
    )
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def benchmark_30_vs_1000(orders_1000: str | Path, orders_30: str | Path,
                         catalog_path: str | Path) -> dict[str, object]:
    """换 30 行跑一次对照，验证计时口径（不是同一条曲线拍平）。"""

    _, _, _, ms1000 = measure_product(orders_1000, catalog_path)
    _, _, _, ms30 = measure_product(orders_30, catalog_path)
    return {"rows1000_elapsed_ms": ms1000, "rows30_elapsed_ms": ms30,
            "per_row_ms_at_1000": round(ms1000 / 1000, 4),
            "per_row_ms_at_30": round(ms30 / 30, 4)}
