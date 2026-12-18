"""命令行入口。

子命令：
- `slice`：读一份提药单，产出带依据的判定表 + 批次摘要（竖切主路径）
- `parity`：压缩 vs 不压缩 对拍（一致率 <阈值退出码非零 + 漏判清单）
- `bench`：实测 benchmark（人工基线 vs 本产品 / 1000 行规模）
- `export`：导出《发药前待确认清单》xlsx（隐私检查）
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .adapters.base import AdapterError
from .adapters.file_drop import load_drug_catalog, load_orders
from .config import load_settings
from .models import Verdict
from .review.engine import run_slice, write_summary_json
from .review.parity import render_markdown, run_parity
from .report.export import export_xlsx

SAMPLE_ROOT = Path(__file__).resolve().parents[2] / "tests" / "samples"
STRESS_ROOT = Path(__file__).resolve().parents[2] / "tests" / "stress"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="inp-review",
        description="住院药房发药用药合规复核 —— 发药前待确认清单",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    slice_cmd = sub.add_parser("slice", help="读一份提药单，产出带依据的判定表")
    slice_cmd.add_argument("--input", required=True, help="HIS 导出提药单路径（xlsx / csv）")
    slice_cmd.add_argument("--catalog", default=None, help="院内药品目录 xlsx；缺省按同目录关键词查找")
    slice_cmd.add_argument("--out", default="out/verdicts.csv", help="判定表输出路径")
    slice_cmd.add_argument("--summary", default="out/batch-summary.json", help="批次摘要输出路径")
    slice_cmd.add_argument("--threshold", type=float, default=None,
                           help="判定信息密度门控阈值（默认 INP_DENSITY_THRESHOLD 或 0.35）")

    parity_cmd = sub.add_parser("parity", help="对拍：压缩 vs 不压缩待确认条目集合一致率")
    parity_cmd.add_argument("--input", default=None, help="提药单路径（默认 tests/samples 样例）")
    parity_cmd.add_argument("--catalog", default=None, help="药品目录路径")
    parity_cmd.add_argument("--threshold", type=float, default=0.95, help="一致率门槛（默认 0.95）")
    parity_cmd.add_argument("--out", default="reports/parity.json", help="对拍报告 JSON 路径")

    bench_cmd = sub.add_parser("bench", help="实测 benchmark（数字不写死）")
    bench_cmd.add_argument("--input", default=None, help="1000 行批次路径（默认 tests/stress/）")
    bench_cmd.add_argument("--catalog", default=None, help="药品目录路径")
    bench_cmd.add_argument("--out", default="reports/bench.json", help="实测数字输出路径")

    export_cmd = sub.add_parser("export", help="导出《发药前待确认清单》xlsx")
    export_cmd.add_argument("--input", required=True, help="判定表 CSV（slice 产物）")
    export_cmd.add_argument("--out", default="out/发药前待确认清单.xlsx", help="导出路径")
    return parser


def _resolve_orders(explicit: str | None, default_dir: Path, keywords: tuple[str, ...] = ("当批",)) -> Path:
    if explicit:
        return Path(explicit)
    from .adapters.file_drop import find_sibling_file
    found = find_sibling_file(default_dir, keywords, (".xlsx", ".csv"))
    if found is None:
        raise AdapterError("E_UNREADABLE_FILE", f"在 {default_dir} 找不到样例提药单", detail="请用 --input 指定")
    return found


def _resolve_catalog(explicit: str | None, orders: Path) -> Path:
    if explicit:
        return Path(explicit)
    from .adapters.file_drop import find_sibling_file
    found = find_sibling_file(orders.parent, ("药品目录", "catalog"), (".xlsx", ".csv"))
    if found is None:
        raise AdapterError("E_UNREADABLE_FILE", "未找到院内药品目录", detail="请用 --catalog 指定")
    return found


def _cmd_slice(args) -> int:
    settings = load_settings()
    if args.threshold is not None:
        settings = type(settings)(**{**settings.__dict__, "density_threshold": args.threshold})
    summary, verdicts = run_slice(args.input, args.out, catalog_path=args.catalog, settings=settings)
    write_summary_json(summary, args.summary)
    print(f"批次 {summary.batch_no}")
    for label, value in (("输入行数", summary.input_rows), ("分派行数", summary.dispatched_rows),
                         ("门控跳过行数", summary.gated_out_rows), ("进入判定行数", summary.judged_rows),
                         ("命中", summary.hit_count), ("不可判定", summary.undecidable_count)):
        print(f"  {label:<10}{value}")
    print(f"  判定表      {Path(args.out)}")
    print(f"  批次摘要    {Path(args.summary)}")
    for note in summary.notes:
        print(f"  · {note}")
    if not verdicts:
        print("  本批没有需要药师确认的条目（不等于「今天没医嘱」）")
    return 0


def _cmd_parity(args) -> int:
    orders = _resolve_orders(args.input, SAMPLE_ROOT)
    catalog = _resolve_catalog(args.catalog, orders)
    report = run_parity(orders, catalog, threshold=args.threshold, out_report=args.out)
    md = Path(args.out).with_suffix(".md")
    md.write_text(render_markdown(report), encoding="utf-8")
    print(f"一致率 {report.agreement:.4f}（门槛 {args.threshold:.2f}）")
    print(f"基线 {report.baseline_count} / 压缩 {report.compressed_count} / 交集 {report.common}")
    if report.missed:
        print("漏判清单：")
        for i in report.missed:
            print(f"  {i.order_no} / {i.rule_id} / {i.basis_clause}")
    print(f"报告 {args.out} / {md}")
    if not report.passed:
        print("对拍未通过：拒绝静默出清单", file=sys.stderr)
        return 1
    return 0


def _cmd_bench(args) -> int:
    from .bench.benchmark import benchmark

    orders = _resolve_orders(args.input, STRESS_ROOT, keywords=("医嘱",))
    catalog = _resolve_catalog(args.catalog, orders)
    result = benchmark(orders, catalog, args.out)
    print("本轮实测（估算不进结论行）：")
    print(f"  输入行数            {result.input_rows}")
    print(f"  门控跳过行数        {result.gated_out_rows}")
    print(f"  判定条目数          {result.verdict_rows}")
    print(f"  端到端耗时          {result.elapsed_ms} ms")
    print(f"  压缩 vs 不压缩一致率 {result.agreement:.4f}")
    print(f"  召回 / 误报 / 漏判 / 净增量  {result.recall_measured} / {result.false_positive_measured} / "
          f"{result.missed_measured} / {result.net_gain_measured}")
    print(f"  结论：{result.conclusion()}")
    print(f"  估算来源：{result.estimate_from_ideas}")
    return 0


def _cmd_export(args) -> int:
    """从 slice 的判定表 CSV 读回条目 → 导出 xlsx（同一数据源，隐私检查）。"""

    import csv
    from .models import Basis, Layer, MedOrderRow, Verdict, VerdictKind

    path = Path(args.input)
    if not path.exists():
        raise AdapterError("E_UNREADABLE_FILE", f"判定表不存在：{path}")
    verdicts: list[Verdict] = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            basis = Basis(row.get("依据文件", ""), row.get("文号", ""), row.get("条款", ""), row.get("依据短引", ""))
            medrow = MedOrderRow(
                encounter_no=row.get("住院号", ""), order_no=row.get("医嘱号", ""),
                drug_name=row.get("药品名称", ""), spec=row.get("规格", ""),
                source_row_no=int(row.get("源行号", "0") or 0), raw_row=row.get("原始医嘱行", ""),
            )
            verdicts.append(Verdict(
                rule_id=row.get("规则编号", ""), rule_name=row.get("规则名称", ""),
                kind=VerdictKind.HIT if row.get("判定") == "命中" else VerdictKind.UNDECIDABLE,
                layer=Layer.RULE, basis=basis, row=medrow, reason=row.get("命中说明", ""),
            ))
    target = export_xlsx(verdicts, args.out, catalog_version="见批次摘要", exported_at="见批次摘要")
    print(f"导出 {target}（{len(verdicts)} 条，隐私检查通过）")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "slice":
            return _cmd_slice(args)
        if args.command == "parity":
            return _cmd_parity(args)
        if args.command == "bench":
            return _cmd_bench(args)
        if args.command == "export":
            return _cmd_export(args)
    except AdapterError as exc:
        print(f"取数失败：{exc}", file=sys.stderr)
        return 2
    parser.error(f"未知子命令：{args.command}")
    return 1


if __name__ == "__main__":  # pragma: no cover - 进程入口
    sys.exit(main())
