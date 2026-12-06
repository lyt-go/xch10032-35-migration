"""设备台账领域服务：按设备编号独立存储，校准履历单独留在 instrument_calib。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.instrument_calib import certificate_no, find_certificate
from app.store import store


class InstrumentLedgerService(BaseModuleService):
    MODULE = "instrument_ledger"
    ENTITY = "设备台账"
    OPERATION_TERM = "登记设备"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "设备编号", "设备名称", "设备类别", "使用测站", "当前资格",
        "现行校准记录号", "最近检定日期", "备注说明",
    ]
    REQUIRED_FIELDS = ["设备编号", "设备名称"]
    STATUS_ORDER = ["待校准", "复检中", "合格", "不合格", "检定中", "已停用"]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(self.MODULE, entry_id)

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        return super().list_entries(**kwargs)

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        code = str(values.get("设备编号") or "").strip()
        if code and any(
            row.get("设备编号") == code for row in store.rows(self.MODULE)
        ):
            return None, [f"设备编号 {code} 已登记，同一设备只保留一条台账"]
        entry, errors = super()._create_entry(values)
        if entry is None:
            return None, errors
        entry["当前资格"] = entry.get("当前资格") or self.STATUS_ORDER[0]
        entry["status"] = entry["当前资格"]
        return entry, errors

    def resolve_certificate(self, token: str) -> dict[str, Any] | None:
        """按证号或原记录号读取一份校准履历（旧证与在途单同样可查）。"""
        return find_certificate(store.rows("instrument_calib"), token)

    def current_certificate(self, device_code: str) -> dict[str, Any] | None:
        """读取设备台账登记的现行校准记录，历史证号不参与现行资格判断。"""
        device = next(
            (row for row in store.rows(self.MODULE)
             if row.get("设备编号") == str(device_code or "").strip()),
            None,
        )
        if device is None:
            return None
        rows = store.rows("instrument_calib")
        token = str(device.get("现行校准记录号") or "")
        return find_certificate(rows, token) if token else None

    def certificate_view(self, token: str) -> dict[str, Any] | None:
        """返回证号、原记录号与设备台账现行资格，便于跨模块核对。"""
        record = self.resolve_certificate(token)
        if record is None:
            return None
        device = next(
            (row for row in store.rows(self.MODULE)
             if row.get("设备编号") == record.get("仪器编号")),
            None,
        )
        return {
            "校准记录号": certificate_no(record),
            "原记录号": record.get("id"),
            "记录id": record.get("id"),
            "仪器编号": record.get("仪器编号"),
            "校准日期": record.get("校准日期"),
            "status": record.get("status"),
            "设备台账": device,
            "是否现行资格": bool(
                device and device.get("现行校准记录号") == certificate_no(record)
                and device.get("当前资格") == "合格"
            ),
        }
