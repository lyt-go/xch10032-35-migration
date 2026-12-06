"""应急演练领域服务：备料时核验设备台账的现行资格，并留档设备与资格回执。"""
from __future__ import annotations

from datetime import date
from typing import Any

from app.services.base import BaseModuleService
from app.services.instrument_calib import certificate_no, find_certificate
from app.store import store

QUALIFIED = "合格"


def _tokens(raw: Any) -> list[str]:
    text = str(raw or "").strip()
    for sep in ("，", "、", ";", "；", "|"):
        text = text.replace(sep, ",")
    return [part.strip() for part in text.split(",") if part.strip()]


class EmergencyDrillService(BaseModuleService):
    MODULE = "emergency_drill"
    ENTITY = "演练记录"
    OPERATION_TERM = "制定方案"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "演练方案", "参与单位", "演练科目", "参与人数", "演练评估",
        "负责人", "演练日期", "备注说明",
        "领用单号", "领用设备编号", "领用资格记录号", "资格核验结论",
        "资格回执", "领用签收",
    ]
    REQUIRED_FIELDS = ["演练方案", "参与单位", "演练科目"]
    STATUS_ORDER = ["计划中", "已准备", "已完成", "评估中", "需改进"]
    ACTION_RULES = {"制定方案": "已准备", "准备物资": "已完成", "完成演练": "评估中", "评估总结": "需改进"}
    NEGATIVE_ACTIONS = []

    # ---- 现行资格核验 ----

    def _ledger_device(self, code: str) -> dict[str, Any] | None:
        return next(
            (row for row in store.rows("instrument_ledger")
             if row.get("设备编号") == str(code or "").strip()),
            None,
        )

    def _qualified_cert(self, record: dict[str, Any] | None) -> bool:
        """只有结论为合格且记载了检定日期的记录，才算一份当时有效的资格。"""
        return bool(
            record
            and str(record.get("status") or "") == QUALIFIED
            and str(record.get("校准日期") or "").strip()
        )

    def _historical_usage(self, device_code: str, current_id: int) -> dict[str, Any] | None:
        """核对旧演练实际用过的合格凭证，返回可供回执引用的历史领用事实。"""
        usages = []
        for drill in store.rows(self.MODULE):
            if str(drill.get("领用设备编号") or "").strip() != device_code:
                continue
            if int(drill.get("id", 0)) >= current_id:
                continue
            cert_token = str(
                drill.get("领用资格记录号") or drill.get("领用校准记录号") or ""
            ).strip()
            if not cert_token:
                continue
            record = find_certificate(store.rows("instrument_calib"), cert_token)
            if record is None or not self._qualified_cert(record):
                return {
                    "ok": False,
                    "drill": drill,
                    "certificate": record,
                    "message": (
                        f"旧演练 {drill.get('演练方案')} 引用的资格 {cert_token} "
                        "查无合格检定记录，不能作为有效领用凭证"
                    ),
                }
            usages.append({
                "演练": drill.get("演练方案"),
                "领用单号": drill.get("领用单号") or f"DRILL-REQ-{int(drill['id']):03d}",
                "校准记录号": certificate_no(record),
                "原记录号": record.get("id"),
                "校准日期": record.get("校准日期"),
                "领用签收": drill.get("领用签收") or "已签收",
            })
        if not usages:
            return None
        latest = max(usages, key=lambda item: str(item.get("校准日期") or ""))
        return {"ok": True, "usages": usages, "latest": latest}

    def _prepare(self, entry: dict[str, Any], values: dict[str, Any]) -> tuple[bool, str]:
        """准备物资的核心校验：一份设备、一份现行有效资格、历史凭证可核对。"""
        device_code = str(values.get("领用设备编号") or "").strip()
        if not device_code:
            return False, "缺少领用设备编号，无法核验设备资格"

        device = self._ledger_device(device_code)
        if device is None:
            return False, f"设备 {device_code} 不在设备台账中，无法核验资格"

        requested = _tokens(values.get("领用资格记录号"))
        calibs = store.rows("instrument_calib")
        known = []
        for token in requested:
            record = find_certificate(calibs, token)
            if record is None:
                return False, f"校准记录 {token} 不存在，无法核验资格"
            if str(record.get("仪器编号") or "").strip() != device_code:
                return False, (
                    f"校准记录 {certificate_no(record)} 属于设备 {record.get('仪器编号')}，"
                    f"与领用设备 {device_code} 不一致"
                )
            known.append(record)

        current_no = str(device.get("现行校准记录号") or "").strip()
        current = find_certificate(calibs, current_no) if current_no else None

        # 同一台设备只认一份当时有效的资格：选择旧证不能覆盖在途结论。
        if not self._qualified_cert(current):
            current_desc = certificate_no(current) if current else current_no or "无"
            state = (current or {}).get("status", "无记录")
            return False, (
                f"设备 {device_code} 的现行资格 {current_desc} 尚未形成检定结论"
                f"（{state}），送检单完成前不能作为演练备料资格"
            )
        if requested and all(
            certificate_no(record) != certificate_no(current) for record in known
        ):
            # 打开的是旧合格证或未出结论的在途单：只作核对，落档仍采用现行证。
            opened = "、".join(certificate_no(record) for record in known)
            if not all(self._qualified_cert(record) for record in known):
                return False, (
                    f"校准记录 {opened} 尚未形成合格结论，"
                    f"演练备料只能采用现行资格 {certificate_no(current)}"
                )

        # 核对同一设备此前的实际领用签收，确认旧演练用过的是有日期的合格凭证。
        history = self._historical_usage(device_code, int(entry.get("id", 0)))
        if history and not history.get("ok"):
            return False, history["message"]

        latest = history["latest"] if history else None
        receipt = (
            f"已核验设备 {device_code} 现行资格 {certificate_no(current)}"
            f"（校准日期 {current.get('校准日期')}），资格有效"
        )
        if latest:
            receipt += (
                f"；历史领用 {latest['领用单号']} 使用 {latest['校准记录号']}"
                f"（校准日期 {latest['校准日期']}）已核对为合格凭证"
            )
        if requested and any(
            certificate_no(record) != certificate_no(current) for record in known
        ):
            receipt += f"；请求打开的历史证号仅作核对，实际采用现行资格 {certificate_no(current)}"

        entry["领用设备编号"] = device_code
        entry["领用资格记录号"] = certificate_no(current)
        entry["资格核验结论"] = f"合格（校准日期 {current.get('校准日期')}）"
        entry["资格回执"] = receipt
        entry["领用单号"] = str(values.get("领用单号") or entry.get("领用单号") or "").strip() or (
            f"DRILL-REQ-{int(entry['id']):03d}"
        )
        signed_at = str(values.get("领用签收") or "").strip() or (
            f"已签收：{entry.get('负责人') or '备料员'} "
            f"{self._sign_date(entry.get('演练日期'))}"
        )
        entry["领用签收"] = signed_at
        return True, receipt

    @staticmethod
    def _sign_date(drill_date: Any) -> str:
        """签收日期取演练日期；演练日期缺失或晚于今天时回落到今天。"""
        text = str(drill_date or "").strip()
        today = date.today().isoformat()
        if text and text <= today:
            return text
        return today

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

        if action == "准备物资":
            ok, message = self._prepare(entry, values)
            if not ok:
                return None, message

        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, (
            f"{self.ENTITY}已{action}；{entry.get('资格回执')}"
            if action == "准备物资" else f"{self.ENTITY}已{action}"
        )
