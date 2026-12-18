"""入口：`python -m inp_review <子命令>`。

竖切阶段先提供 `slice`（读提药单 → 一条带依据的判定 → out/verdicts.csv）；
托盘与主窗口在后续任务接入（见 plan.md §3）。
"""

from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":  # pragma: no cover - 进程入口
    sys.exit(main())
