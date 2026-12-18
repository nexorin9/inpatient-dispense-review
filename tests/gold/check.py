#!/usr/bin/env python3
"""金标准夹具自检：例数 / 负样本占比 / 字段完整率 / 住院例数 / 负样本分类。

用法：python tests/gold/check.py
退出码非 0 表示夹具不达标；门槛数字来自 task.json T4 proof 与 spec.md §5。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
CASES = HERE / "cases.json"
REQUIRED = (
    "case_id", "input", "expected_verdict", "expected_basis",
    "expected_layer", "is_negative", "source", "annotators",
)
VALID_VERDICTS = {"拦截", "不拦截", "不可判定", "待裁定"}


def load_cases() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


def check() -> dict[str, object]:
    cases = load_cases()
    total = len(cases)
    complete = sum(1 for c in cases if all(k in c and c[k] not in (None, "", []) for k in REQUIRED))
    rate = complete / total if total else 0.0
    negatives = sum(1 for c in cases if c["is_negative"])
    neg_ratio = negatives / total if total else 0.0
    inpatient = sum(1 for c in cases if c.get("scoring_scope") == "inpatient")
    bad_verdict = [c["case_id"] for c in cases if c["expected_verdict"] not in VALID_VERDICTS]
    # 负样本四类：应判不出 / 应拒绝(待裁定) / 应判错(边界) / 应拒判(不可判定)
    by_verdict: dict[str, int] = {}
    for c in cases:
        by_verdict[c["expected_verdict"]] = by_verdict.get(c["expected_verdict"], 0) + 1

    result = {
        "总数": total,
        "住院例数": inpatient,
        "负样本数": negatives,
        "负样本占比": round(neg_ratio, 4),
        "字段完整率": round(rate, 4),
        "判定分布": by_verdict,
        "非法判定值": bad_verdict,
        "达标": (total >= 60 and inpatient >= 40 and neg_ratio >= 0.50 and rate == 1.0 and not bad_verdict),
    }
    return result


def main() -> int:
    r = check()
    print(f"总数           {r['总数']}       （门槛 ≥60）")
    print(f"住院例数       {r['住院例数']}       （门槛 ≥40）")
    print(f"负样本数       {r['负样本数']}       （门槛 ≥30）")
    print(f"负样本占比     {r['负样本占比']:.2%}  （门槛 ≥50%）")
    print(f"字段完整率     {r['字段完整率']:.2%}  （门槛 100%）")
    print(f"判定分布       {r['判定分布']}")
    print(f"达标           {'是' if r['达标'] else '否'}")
    return 0 if r["达标"] else 1


if __name__ == "__main__":
    sys.exit(main())
