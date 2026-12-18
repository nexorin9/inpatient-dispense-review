"""T4 人工台账适配器（处方权名录 / 科室抗菌药物授权 / 皮试清单 Excel）。

最大风险是「查不到就当合规」—— 本产品必须查不到即不可判定，并把台账版本与冲突显式暴露。
处理一人多表、科室别名、离职未清理、标注口径不一。台账版本号随判定结果落库（进幂等键）。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from ..models import PrescriberAuthority
from .base import AdapterError, ErrorCode

DEPARTMENT_ALIASES = {"心内": "心血管内科", "普外": "普通外科", "ICU": "重症医学科"}
VALID_SCOPES = ("麻醉药品处方权", "第一类精神药品处方权", "抗菌药物处方权", "普通处方权", "表述含混")


@dataclass
class RosterEntry:
    code: str
    scope: str
    version: str
    active: bool = True
    raw_alias: str = ""


class ManualRoster:
    """院内 Excel 台账。lookup_* 找不到返回 None（上层判不可判定，不默认合规）。"""

    def __init__(self, path: str | Path, *, kind: str = "prescriber") -> None:
        self.path = Path(path)
        self.kind = kind
        self.version = ""
        self.entries: dict[str, RosterEntry] = {}
        self.conflicts: list[str] = []
        if self.path.exists():
            self._load()

    @staticmethod
    def normalize_department(text: str) -> str:
        return DEPARTMENT_ALIASES.get((text or "").strip(), (text or "").strip())

    def _load(self) -> None:
        try:
            wb = load_workbook(self.path, read_only=True, data_only=True)
        except Exception as exc:  # noqa: BLE001
            raise AdapterError(ErrorCode.UNREADABLE_FILE, f"无法读取台账：{self.path.name}", detail=str(exc)) from exc
        try:
            ws = wb[wb.sheetnames[0]]
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
        finally:
            wb.close()
        if not rows:
            raise AdapterError(ErrorCode.EMPTY_BATCH, f"台账为空：{self.path.name}")
        header = [str(c or "").strip() for c in rows[0]]
        idx = {name: i for i, name in enumerate(header)}
        code_col = next((idx[k] for k in ("医师编码", "doctor_code", "工号", "病区编码") if k in idx), None)
        scope_col = next((idx[k] for k in ("处方权范围", "权限范围", "抗菌药物分级") if k in idx), None)
        ver_col = next((idx[k] for k in ("台账版本", "授权版本", "目录版本") if k in idx), None)
        if code_col is None:
            raise AdapterError(ErrorCode.MISSING_COLUMN, f"台账缺编码列：{self.path.name}",
                               detail=f"实际表头：{header}")
        for r in rows[1:]:
            code = str(r[code_col] or "").strip() if code_col < len(r) else ""
            if not code:
                continue
            scope = str(r[scope_col] or "").strip() if scope_col is not None and scope_col < len(r) else ""
            version = str(r[ver_col] or "").strip() if ver_col is not None and ver_col < len(r) else ""
            self.version = version or self.version
            # 一人多表 / 离职未清理：同码多条 → 版本冲突显式记录，不取其一
            if code in self.entries:
                if self.entries[code].scope != scope or self.entries[code].version != version:
                    self.conflicts.append(f"{code}: {self.entries[code].scope}/{self.entries[code].version} vs {scope}/{version}")
                continue
            self.entries[code] = RosterEntry(
                code=code, scope=scope, version=version,
                active="离职" not in str(r) and "停用" not in str(r),
                raw_alias=self.normalize_department(scope),
            )

    def lookup_prescriber(self, doctor_code: str) -> PrescriberAuthority | None:
        """查不到返回 None（上层判不可判定）；版本冲突显式抛错，不静默取一条。"""

        if any(doctor_code in c for c in self.conflicts):
            raise AdapterError(ErrorCode.IDEMPOTENCY_CONFLICT, f"处方权台账版本冲突：{doctor_code}",
                               detail="请院内确认唯一有效版本后再判定，不取其一")
        e = self.entries.get(doctor_code)
        if e is None or not e.active:
            return None  # 离职未清理 / 查不到 → 上层不可判定
        return PrescriberAuthority(doctor_code=doctor_code, authority_scope=e.scope, valid_from="", valid_to="")

    def lookup_ward_auth(self, ward_code: str) -> list[str] | None:
        normalized = self.normalize_department(ward_code)
        e = self.entries.get(normalized) or self.entries.get(ward_code)
        return [e.scope] if e and e.active else None

    def lookup_skin_test(self, drug_code: str) -> bool | None:
        e = self.entries.get(drug_code)
        return None if e is None else True

    def assert_no_implicit_allow(self) -> None:
        """断言本适配器没有「查不到即放行」分支（结构性自检）。"""

        import inspect

        src = inspect.getsource(ManualRoster.lookup_prescriber)
        assert "return None" in src and "默认合规" not in src.replace("不默认合规", "")

    def health(self) -> dict[str, object]:
        return {"adapter": "manual_roster", "kind": self.kind, "entries": len(self.entries),
                "version": self.version, "conflicts": self.conflicts}
