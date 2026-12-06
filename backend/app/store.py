"""Durable module records; a write transaction holds its snapshot through validation."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from app.seed import SEED_ROWS


class Store:
    def __init__(self):
        self.path = Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.active = ContextVar("workbench_transaction", default=None)
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [
                    (name, json.dumps(rows, ensure_ascii=False))
                    for name, rows in SEED_ROWS.items()
                ],
            )
            self._migrate_instrument_ledger(db)

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @contextmanager
    def edit(self, module):
        with self.edit_many(module) as records:
            yield records[module]

    @contextmanager
    def edit_many(self, *modules):
        """在一个写事务里同时读写多个模块，避免跨模块更新时拿到半份快照。"""
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            records = {module: self.read(db, module) for module in modules}
            token = self.active.set((db, records))
            try:
                yield records
                for module, rows in records.items():
                    db.execute(
                        "UPDATE modules SET records=? WHERE name=?",
                        (json.dumps(rows, ensure_ascii=False), module),
                    )
            finally:
                self.active.reset(token)

    def _migrate_instrument_ledger(self, db) -> None:
        """把旧的“按校准记录统计”的台账补齐为设备台账 + 校准履历。

        迁移可重复执行：已迁移过的记录只补缺，不覆盖后续业务产生的数据。
        """
        calibs = self.read(db, "instrument_calib")
        ledger = self.read(db, "instrument_ledger")
        if not calibs and not ledger:
            # 全新库：种子已落库，无需迁移。
            return
        by_code = {row.get("校准记录号") for row in calibs if row.get("校准记录号")}
        changed_calibs = False

        # 旧记录号即原 id，继续有效；同时补一个稳定的校准记录号便于按证号核对。
        for row in calibs:
            if not row.get("校准记录号"):
                row["校准记录号"] = f"CAL-{int(row['id']):04d}"
                changed_calibs = True

        # 在途复检记录是迁移后的新履历，旧库里没有时补入，保留原 id 9。
        if "CAL-0009" not in by_code:
            source = next(
                (row for row in SEED_ROWS["instrument_calib"] if row.get("校准记录号") == "CAL-0009"),
                None,
            )
            if source and "CAL-0009" not in {
                row.get("校准记录号") for row in calibs
            }:
                calibs.append(dict(source))
                changed_calibs = True

        # 一个设备编号只建一台台账，历史校准记录继续留在 instrument_calib。
        existing_codes = {row.get("设备编号") for row in ledger}
        next_id = max((int(row.get("id", 0)) for row in ledger), default=0) + 1
        defaulted_ledger = False
        for code in sorted({row.get("仪器编号") for row in calibs if row.get("仪器编号")}):
            if code in existing_codes:
                continue
            history = [row for row in calibs if row.get("仪器编号") == code]
            latest = max(history, key=lambda row: int(row.get("id", 0)))
            status = latest.get("status", "待校准")
            pending = bool(latest.get("pending"))
            if status == "合格" and str(latest.get("校准日期") or "").strip():
                qualified = "合格"
            elif status in {"待校准", "已校准", "在途送检", "检定中"}:
                qualified = "复检中"
            else:
                qualified = status or "待校准"
            ledger.append({
                "id": next_id,
                "status": status,
                "pending": pending,
                "abnormal": bool(latest.get("abnormal")),
                "设备编号": code,
                "设备名称": latest.get("仪器名称", ""),
                "设备类别": "",
                "使用测站": "",
                "当前资格": qualified,
                "现行校准记录号": latest.get("校准记录号", ""),
                "最近检定日期": latest.get("校准日期", ""),
                "备注说明": "由旧校准台账迁移生成",
            })
            next_id += 1
            defaulted_ledger = True

        if changed_calibs:
            db.execute(
                "UPDATE modules SET records=? WHERE name=?",
                (json.dumps(calibs, ensure_ascii=False), "instrument_calib"),
            )
        if defaulted_ledger:
            db.execute(
                "INSERT INTO modules(name, records) VALUES(?,?) "
                "ON CONFLICT(name) DO UPDATE SET records=excluded.records",
                ("instrument_ledger", json.dumps(ledger, ensure_ascii=False)),
            )

    @staticmethod
    def read(db, module):
        row = db.execute(
            "SELECT records FROM modules WHERE name=?", (module,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self):
        with closing(self.connect()) as db:
            return [
                name for (name,) in db.execute("SELECT name FROM modules ORDER BY name")
            ]

    def rows(self, module):
        active = self.active.get()
        if active:
            db, records = active
            return records[module] if module in records else self.read(db, module)
        with closing(self.connect()) as db:
            return self.read(db, module)

    def find(self, module, entry_id):
        return next((row for row in self.rows(module) if row["id"] == entry_id), None)

    def overview(self):
        with closing(self.connect()) as db:
            modules = []
            for key, encoded in db.execute(
                "SELECT name, records FROM modules ORDER BY name"
            ):
                rows = json.loads(encoded)
                modules.append(
                    dict(
                        name=key,
                        created=len(rows),
                        pending=sum(bool(r.get("pending")) for r in rows),
                        abnormal=sum(bool(r.get("abnormal")) for r in rows),
                    )
                )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}

    # ---- 跨模块查询方法 ----

    def cross_query(self, *modules: str) -> dict[str, list[dict]]:
        """批量加载多个模块的数据，返回 {模块名: [记录, ...]}。

        用于跨模块聚合分析，避免多次独立调用 rows()。
        """
        result: dict[str, list[dict]] = {}
        with closing(self.connect()) as db:
            placeholders = ",".join("?" * len(modules)) if modules else ""
            rows = db.execute(
                f"SELECT name, records FROM modules WHERE name IN ({placeholders})",
                modules,
            ).fetchall()
            loaded = {row[0]: json.loads(row[1]) for row in rows}
        for mod in modules:
            result[mod] = loaded.get(mod, [])
        return result

    def find_by_field(self, module: str, field: str, value: str) -> list[dict]:
        """按字段名和值在指定模块中查找匹配记录。

        >>> store.find_by_field("water_level", "关联测站", "三峡坝前水文站")
        [{"id": 1, "关联测站": "三峡坝前水文站", ...}, ...]
        """
        return [r for r in self.rows(module) if r.get(field) == value]

    def stations_by_basin(self) -> dict[str, list[dict]]:
        """按所在流域对所有测站分组，返回 {流域名: [测站记录, ...]}。"""
        basins: dict[str, list[dict]] = {}
        for st in self.rows("station_register"):
            basin = st.get("所在流域", "未知流域")
            basins.setdefault(basin, []).append(st)
        return basins

    def chain_data(self, chain: str) -> dict[str, list[dict]]:
        """根据链路标识加载关联数据。

        - "hydrology": stations, water_level, flow_rate, rainfall_monitor, flood_warning, report_telegram
        - "water_quality": water_quality, pollution_event, basin_survey
        - "sediment": sediment_test, flow_rate, water_resource, station_register
        - "reservoir": reservoir_oper, water_level, flood_warning, station_register
        - "groundwater": groundwater_level, water_resource, expend_budget
        - "management": instrument_calib, emergency_drill, hydrology_archive, public_service

        返回 dict[str, list[dict]]，每个 key 是模块名，value 是该模块的所有记录。
        """
        chains: dict[str, list[str]] = {
            "hydrology": [
                "station_register", "water_level", "flow_rate",
                "rainfall_monitor", "flood_warning", "report_telegram",
            ],
            "water_quality": ["water_quality", "pollution_event", "basin_survey"],
            "sediment": ["sediment_test", "flow_rate", "water_resource", "station_register"],
            "reservoir": ["reservoir_oper", "water_level", "flood_warning", "station_register"],
            "groundwater": ["groundwater_level", "water_resource", "expend_budget"],
            "management": ["instrument_calib", "emergency_drill", "hydrology_archive", "public_service"],
        }
        modules = chains.get(chain, [])
        return self.cross_query(*modules)


store = Store()
