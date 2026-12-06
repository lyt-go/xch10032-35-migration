"""仪器校准领域服务：校准履历独立保存，检定结论同时回写设备台账的现行资格。"""
from __future__ import annotations

from datetime import date
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 这些状态表示检定尚未形成结论，不能作为演练备料的现行资格。
IN_PROGRESS_STATUSES = {"待校准", "已校准", "在途送检", "检定中"}
QUALIFIED_STATUS = "合格"


def certificate_no(row: dict[str, Any]) -> str:
    """校准履历的稳定证号：迁移后补的 CAL 号，缺省时回落到原记录 id。"""
    return str(row.get("校准记录号") or row.get("id") or "")


def find_certificate(rows: list[dict[str, Any]], token: str) -> dict[str, Any] | None:
    """按新证号、原记录号或数值 id 查找同一份校准履历。"""
    token = str(token or "").strip()
    if not token:
        return None
    for row in rows:
        if certificate_no(row) == token:
            return row
        if str(row.get("id")) == token:
            return row
    return None


class InstrumentCalibService(BaseModuleService):
    MODULE = "instrument_calib"
    ENTITY = "校准记录"
    OPERATION_TERM = "送检校准"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "仪器名称", "仪器编号", "校准记录号", "校准参数", "校准结果",
        "校准单位", "校准人", "校准日期", "备注说明",
    ]
    REQUIRED_FIELDS = ["仪器名称", "仪器编号", "校准参数"]
    STATUS_ORDER = ["待校准", "已校准", "合格", "不合格", "已停用"]
    # 送检/记录结论属于检定履历动作；“判定合格/判定不合格”保留原有业务写法。
    ACTION_RULES = {
        "送检校准": "已校准",
        "记录结果": "合格",
        "判定合格": "不合格",
        "判定不合格": "已停用",
    }
    NEGATIVE_ACTIONS = ["判定合格", "判定不合格"]

    # 校准履历与设备台账必须落在同一个事务里，避免现行资格只改了一半。
    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        with store.edit_many(self.MODULE, "instrument_ledger") as records:
            return self._create_entry(values)

    def run_action(
        self, entry_id: int, action: str, values: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        with store.edit_many(self.MODULE, "instrument_ledger"):
            return self._run_action(entry_id, action, values)

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super()._create_entry(values)
        if entry is None:
            return None, missing

        entry["校准记录号"] = str(
            values.get("校准记录号") or f"CAL-{int(entry['id']):04d}"
        )
        entry["仪器编号"] = str(values.get("仪器编号") or "").strip()
        entry["校准日期"] = str(values.get("校准日期") or "").strip()
        self._sync_ledger(entry)
        return entry, []

    def _run_action(
        self, entry_id: int, action: str, values: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        values = values or {}
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        # 检定结论必须落到具体日期与结果上，才可能成为设备现行资格。
        if action in ("记录结果", "判定合格", "判定不合格"):
            result = str(values.get("校准结果") or "").strip()
            if result:
                entry["校准结果"] = result
            if target == QUALIFIED_STATUS:
                entry["校准日期"] = (
                    str(values.get("校准日期") or entry.get("校准日期") or "").strip()
                    or date.today().isoformat()
                )
                if not str(entry.get("校准结果") or "").strip():
                    entry["校准结果"] = "合格"
            elif not str(values.get("校准日期") or entry.get("校准日期") or "").strip():
                entry["校准日期"] = date.today().isoformat()
            for field in ("校准单位", "校准人"):
                if str(values.get(field) or "").strip():
                    entry[field] = values[field]

        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS

        self._sync_ledger(entry)
        return entry, f"{self.ENTITY}已{action}"

    def _sync_ledger(self, entry: dict[str, Any]) -> None:
        """把最新一份检定履历回写为设备台账的现行资格。

        同一设备编号只对应一条设备台账；更早的证号留作历史，不再视为现行资格。
        """
        code = str(entry.get("仪器编号") or "").strip()
        if not code:
            return
        ledger = store.rows("instrument_ledger")
        device = next((row for row in ledger if row.get("设备编号") == code), None)
        if device is None:
            return

        # 只有比台账当前记录更新的履历才改变现行资格，避免回填旧证覆盖新证。
        current = find_certificate(
            store.rows("instrument_calib"), str(device.get("现行校准记录号") or "")
        )
        if current is not None and int(current.get("id", 0)) > int(entry.get("id", 0)):
            return

        device["现行校准记录号"] = certificate_no(entry)
        status = str(entry.get("status") or "")
        if status == QUALIFIED_STATUS and str(entry.get("校准日期") or "").strip():
            device["status"] = QUALIFIED_STATUS
            device["当前资格"] = QUALIFIED_STATUS
            device["pending"] = False
            device["abnormal"] = False
            device["最近检定日期"] = entry.get("校准日期")
        elif status in IN_PROGRESS_STATUSES:
            device["status"] = "复检中"
            device["当前资格"] = "复检中"
            device["pending"] = True
            device["abnormal"] = False
        else:
            device["status"] = status or "待校准"
            device["当前资格"] = status or "待校准"
            device["pending"] = bool(entry.get("pending"))
            device["abnormal"] = bool(entry.get("abnormal"))
