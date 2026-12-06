"""跨模块聚合查询端点：按业务链路查询关联数据，支持仪表板展示。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.seed import SEED_ROWS
from app.store import store
from app.services import SERVICES

router = APIRouter(prefix="/api/cross", tags=["跨模块聚合"])


def _rows(module: str) -> list[dict[str, Any]]:
    return store.rows(module)


# ===== 1. 水情链路: station_register → water_level + flow_rate + rainfall_monitor → flood_warning → report_telegram =====
@router.get("/hydrology")
def hydrology_chain() -> dict[str, Any]:
    """水情链路聚合：每个测站关联水位、流量、雨量、洪水预警和报汛数据。"""
    stations = _rows("station_register")
    water_levels = _rows("water_level")
    flow_rates = _rows("flow_rate")
    rainfalls = _rows("rainfall_monitor")
    warnings = _rows("flood_warning")
    telegrams = _rows("report_telegram")

    chains: list[dict[str, Any]] = []
    for station in stations:
        station_name = station.get("测站名称", "")
        station_code = station.get("测站编号", "")
        basin = station.get("所在流域", "")

        item = {
            "station": {f: station.get(f) for f in ["id", "测站编号", "测站名称", "所在流域", "测站类型", "status"]},
            "water_level": [wl for wl in water_levels if wl.get("关联测站") == station_name],
            "flow_rate": [fr for fr in flow_rates if fr.get("关联测站") == station_name],
            "rainfall": [rf for rf in rainfalls if rf.get("关联测站") == station_name],
            "flood_warning": [fw for fw in warnings if fw.get("影响流域") == basin],
            "report_telegram": [rt for rt in telegrams if rt.get("发报测站") == station_code],
        }
        # 统计异常数量
        item["alerts"] = {
            "超警戒水位": sum(1 for wl in item["water_level"] if wl.get("status") == "超警戒"),
            "超保证水位": sum(1 for wl in item["water_level"] if wl.get("status") == "超保证"),
            "暴雨站点": sum(1 for rf in item["rainfall"] if rf.get("status") == "暴雨"),
            "已发布预警": sum(1 for fw in item["flood_warning"] if fw.get("status") == "已发布"),
        }
        chains.append(item)

    return {
        "chain": "水情链路",
        "path": "测站登记 → 水位监测/流量监测/雨量监测 → 洪水预警 → 报汛电报",
        "stations": chains,
        "summary": {
            "测站总数": len(stations),
            "超警戒站点": sum(1 for wl in water_levels if wl.get("status") == "超警戒"),
            "超保证站点": sum(1 for wl in water_levels if wl.get("status") == "超保证"),
            "暴雨站点": sum(1 for rf in rainfalls if rf.get("status") == "暴雨"),
            "已发布预警": sum(1 for fw in warnings if fw.get("status") == "已发布"),
            "报汛总数": len(telegrams),
            "已收报": sum(1 for rt in telegrams if rt.get("status") == "已收报"),
        },
    }


# ===== 2. 水质链路: water_quality → pollution_event → basin_survey =====
@router.get("/water-quality")
def water_quality_chain() -> dict[str, Any]:
    """水质链路聚合：水质监测数据关联污染事件和流域调查。"""
    qualities = _rows("water_quality")
    events = _rows("pollution_event")
    surveys = _rows("basin_survey")

    chains: list[dict[str, Any]] = []
    for q in qualities:
        section = q.get("采样断面", "")
        # 通过"断面"模糊匹配查找关联事件（断面名称通常包含在河段中或有重合）
        related_events = []
        for ev in events:
            ev_section = ev.get("发生河段", "")
            # 匹配：断面名称中相同的流域关键词
            q_key = section.replace("断面", "").replace("坝前", "").strip()
            ev_key = ev_section.replace("断面", "").replace("坝前", "").strip()
            if q_key and ev_key and (q_key in ev_key or ev_key in q_key):
                related_events.append(ev)

        item = {
            "water_quality": {f: q.get(f) for f in ["id", "采样断面", "采样深度", "水温", "pH值", "溶解氧", "氨氮", "status"]},
            "pollution_events": [{"id": e["id"], "事件编号": e.get("事件编号"), "污染物": e.get("污染物"), "status": e["status"]} for e in related_events],
            "pollution_count": len(related_events),
        }
        chains.append(item)

    return {
        "chain": "水质链路",
        "path": "水质监测 → 污染事件 → 流域调查",
        "qualities": chains,
        "summary": {
            "水质采样总数": len(qualities),
            "超标站点": sum(1 for q in qualities if q.get("status") == "超标"),
            "达标站点": sum(1 for q in qualities if q.get("status") == "达标"),
            "污染事件总数": len(events),
            "处置中事件": sum(1 for e in events if e.get("status") == "处置中"),
            "已消除事件": sum(1 for e in events if e.get("status") == "已消除"),
            "流域调查总数": len(surveys),
        },
    }


# ===== 3. 泥沙链路: sediment_test → flow_rate → water_resource =====
@router.get("/sediment")
def sediment_chain() -> dict[str, Any]:
    """泥沙链路聚合：泥沙测验关联流量和流域水资源公报。"""
    sediments = _rows("sediment_test")
    flow_rates = _rows("flow_rate")
    resources = _rows("water_resource")

    chains: list[dict[str, Any]] = []
    for s in sediments:
        station_name = s.get("关联测站", "")
        related_flows = [fr for fr in flow_rates if fr.get("关联测站") == station_name]

        # 通过测站对应的流域找水资源公报
        stations = _rows("station_register")
        basin = ""
        for st in stations:
            if st.get("测站名称") == station_name:
                basin = st.get("所在流域", "")
                break
        related_resources = [wr for wr in resources if wr.get("公报范围") == basin]

        item = {
            "sediment": {f: s.get(f) for f in ["id", "关联测站", "含沙量", "输沙率", "颗粒级配", "status"]},
            "flow_rate": [{"id": fr["id"], "流量值": fr.get("流量值"), "流速": fr.get("流速"), "status": fr["status"]} for fr in related_flows],
            "water_resource": [{"id": wr["id"], "公报年份": wr.get("公报年份"), "水资源量": wr.get("水资源量"), "status": wr["status"]} for wr in related_resources],
            "basin": basin,
        }
        chains.append(item)

    return {
        "chain": "泥沙链路",
        "path": "泥沙测验 → 流量监测 → 水资源公报",
        "sediments": chains,
        "summary": {
            "泥沙测验总数": len(sediments),
            "已分析": sum(1 for s in sediments if s.get("status") == "已分析"),
            "需复核": sum(1 for s in sediments if s.get("status") == "需复核"),
        },
    }


# ===== 4. 水库链路: reservoir_oper → water_level → flood_warning =====
@router.get("/reservoir")
def reservoir_chain() -> dict[str, Any]:
    """水库链路聚合：水库运行关联水位和洪水预警。"""
    reservoirs = _rows("reservoir_oper")
    water_levels = _rows("water_level")
    warnings = _rows("flood_warning")

    chains: list[dict[str, Any]] = []
    for res in reservoirs:
        res_name = res.get("水库名称", "")
        # 通过名称模糊匹配：三峡水库→三峡、小浪底→花园口/小浪底
        keywords = res_name.replace("水库", "").replace("水电站", "").strip()

        related_levels = []
        for wl in water_levels:
            station = wl.get("关联测站", "")
            if keywords and station and (keywords in station or station in keywords):
                related_levels.append(wl)

        # 匹配流域
        basin = ""
        stations = _rows("station_register")
        for st in stations:
            station_name = st.get("测站名称", "")
            if keywords and station_name and (keywords in station_name or station_name in keywords):
                basin = st.get("所在流域", "")
                break

        if not basin and res_name == "三峡水库":
            basin = "长江流域"
        elif not basin and res_name == "小浪底水库":
            basin = "黄河流域"
        elif not basin and "龙滩" in res_name:
            basin = "珠江流域"

        related_warnings = [fw for fw in warnings if fw.get("影响流域") == basin]

        item = {
            "reservoir": {f: res.get(f) for f in ["id", "水库名称", "库水位", "库容", "入库流量", "出库流量", "status"]},
            "water_levels": [{"id": wl["id"], "关联测站": wl.get("关联测站"), "水位值": wl.get("水位值"), "status": wl["status"]} for wl in related_levels],
            "flood_warnings": [{"id": fw["id"], "预警编号": fw.get("预警编号"), "预警等级": fw.get("预警等级"), "status": fw["status"]} for fw in related_warnings],
            "basin": basin,
        }
        chains.append(item)

    return {
        "chain": "水库链路",
        "path": "水库运行 → 水位监测 → 洪水预警",
        "reservoirs": chains,
        "summary": {
            "水库总数": len(reservoirs),
            "调洪运用": sum(1 for r in reservoirs if r.get("status") == "调洪运用"),
            "正常运行": sum(1 for r in reservoirs if r.get("status") == "正常运行"),
        },
    }


# ===== 5. 地下水链路: groundwater_level → water_resource → expend_budget =====
@router.get("/groundwater")
def groundwater_chain() -> dict[str, Any]:
    """地下水链路聚合：地下水监测关联水资源公报和经费预算。"""
    groundwaters = _rows("groundwater_level")
    resources = _rows("water_resource")
    budgets = _rows("expend_budget")

    chains: list[dict[str, Any]] = []
    for gw in groundwaters:
        well_id = gw.get("监测井号", "")
        # 通过监测井号的前缀推断区域（GW-TH=太湖, GW-HH=黄河/淮河, GW-ZJ=珠江等）
        region_hint = ""
        if "TH" in well_id:
            region_hint = "太湖流域"
        elif "HH" in well_id:
            region_hint = "黄河流域"
        elif "ZJ" in well_id:
            region_hint = "珠江流域"
        elif "SH" in well_id:
            region_hint = "松花江流域"
        elif "XJ" in well_id:
            region_hint = "内陆河流域"
        else:
            region_hint = ""

        related_resources = [wr for wr in resources if wr.get("公报范围") == region_hint]
        related_budgets = [b for b in budgets]

        item = {
            "groundwater": {f: gw.get(f) for f in ["id", "监测井号", "地下水埋深", "地下水水位", "水温", "status"]},
            "water_resource": [{"id": wr["id"], "公报年份": wr.get("公报年份"), "水资源量": wr.get("水资源量"), "status": wr["status"]} for wr in related_resources],
            "region": region_hint,
        }
        chains.append(item)

    return {
        "chain": "地下水链路",
        "path": "地下水监测 → 水资源公报 → 经费预算",
        "groundwaters": chains,
        "summary": {
            "地下水观测总数": len(groundwaters),
            "正常井数": sum(1 for g in groundwaters if g.get("status") == "正常"),
            "下降显著": sum(1 for g in groundwaters if g.get("status") == "下降显著"),
            "上升显著": sum(1 for g in groundwaters if g.get("status") == "上升显著"),
            "公报总数": len(resources),
            "已发布公报": sum(1 for r in resources if r.get("status") == "已发布"),
        },
    }


# ===== 6. 管理链路: instrument_calib, emergency_drill, hydrology_archive, public_service =====
@router.get("/management")
def management_chain() -> dict[str, Any]:
    """管理链路聚合：设备台账、校准履历、应急演练、资料整编和公众服务的综合概览。

    仪器总数按设备编号去重，同一台 INST-001 无论有多少份校准履历只计一台。
    """
    calibs = _rows("instrument_calib")
    ledger = _rows("instrument_ledger")
    drills = _rows("emergency_drill")
    archives = _rows("hydrology_archive")
    services = _rows("public_service")

    return {
        "chain": "管理链路",
        "path": "仪器校准 + 应急演练 + 资料整编 + 公众服务",
        "modules": [
            {
                "module": "instrument_ledger",
                "name": "设备台账",
                "entity": "设备台账",
                "total": len(ledger),
                "by_status": {
                    "合格": sum(1 for d in ledger if d.get("当前资格") == "合格"),
                    "复检中": sum(1 for d in ledger if d.get("当前资格") == "复检中"),
                    "检定中": sum(1 for d in ledger if d.get("当前资格") == "检定中"),
                    "待校准": sum(1 for d in ledger if d.get("当前资格") == "待校准"),
                    "不合格": sum(1 for d in ledger if d.get("当前资格") == "不合格"),
                    "已停用": sum(1 for d in ledger if d.get("当前资格") == "已停用"),
                },
                "abnormal": sum(1 for d in ledger if d.get("abnormal")),
                "items": [
                    {
                        "id": d["id"], "设备编号": d.get("设备编号"),
                        "设备名称": d.get("设备名称"), "当前资格": d.get("当前资格"),
                        "现行校准记录号": d.get("现行校准记录号"), "status": d.get("status"),
                    }
                    for d in ledger
                ],
            },
            {
                "module": "instrument_calib",
                "name": "仪器校准",
                "entity": "校准记录",
                "total": len(calibs),
                "by_status": {
                    "合格": sum(1 for c in calibs if c.get("status") == "合格"),
                    "不合格": sum(1 for c in calibs if c.get("status") == "不合格"),
                    "已校准": sum(1 for c in calibs if c.get("status") == "已校准"),
                    "待校准": sum(1 for c in calibs if c.get("status") == "待校准"),
                    "已停用": sum(1 for c in calibs if c.get("status") == "已停用"),
                },
                "abnormal": sum(1 for c in calibs if c.get("abnormal")),
                "items": [
                    {
                        "id": c["id"], "仪器名称": c.get("仪器名称"),
                        "仪器编号": c.get("仪器编号"),
                        "校准记录号": c.get("校准记录号"), "校准日期": c.get("校准日期"),
                        "status": c["status"],
                    }
                    for c in calibs
                ],
            },
            {
                "module": "emergency_drill",
                "name": "应急演练",
                "entity": "演练记录",
                "total": len(drills),
                "by_status": {
                    "计划中": sum(1 for d in drills if d.get("status") == "计划中"),
                    "已准备": sum(1 for d in drills if d.get("status") == "已准备"),
                    "已完成": sum(1 for d in drills if d.get("status") == "已完成"),
                    "评估中": sum(1 for d in drills if d.get("status") == "评估中"),
                    "需改进": sum(1 for d in drills if d.get("status") == "需改进"),
                },
                "abnormal": sum(1 for d in drills if d.get("abnormal")),
                "items": [{"id": d["id"], "演练方案": d.get("演练方案"), "演练日期": d.get("演练日期"), "status": d["status"]} for d in drills],
            },
            {
                "module": "hydrology_archive",
                "name": "资料整编",
                "entity": "整编档案",
                "total": len(archives),
                "by_status": {
                    "待整编": sum(1 for a in archives if a.get("status") == "待整编"),
                    "整编中": sum(1 for a in archives if a.get("status") == "整编中"),
                    "已审查": sum(1 for a in archives if a.get("status") == "已审查"),
                    "已刊印": sum(1 for a in archives if a.get("status") == "已刊印"),
                    "已归档": sum(1 for a in archives if a.get("status") == "已归档"),
                },
                "abnormal": sum(1 for a in archives if a.get("abnormal")),
                "items": [{"id": a["id"], "整编项目": a.get("整编项目"), "整编年度": a.get("整编年度"), "status": a["status"]} for a in archives],
            },
            {
                "module": "public_service",
                "name": "公众服务",
                "entity": "服务记录",
                "total": len(services),
                "by_status": {
                    "待受理": sum(1 for s in services if s.get("status") == "待受理"),
                    "已受理": sum(1 for s in services if s.get("status") == "已受理"),
                    "已办结": sum(1 for s in services if s.get("status") == "已办结"),
                    "需跟进": sum(1 for s in services if s.get("status") == "需跟进"),
                    "已评价": sum(1 for s in services if s.get("status") == "已评价"),
                },
                "abnormal": sum(1 for s in services if s.get("abnormal")),
                "items": [{"id": s["id"], "服务内容": s.get("服务内容"), "服务对象": s.get("服务对象"), "status": s["status"]} for s in services],
            },
        ],
        "summary": {
            "仪器总数": len({d.get("设备编号") for d in ledger}),
            "合格仪器": sum(1 for d in ledger if d.get("当前资格") == "合格"),
            "校准记录数": len(calibs),
            "演练总数": len(drills),
            "已完成演练": sum(1 for d in drills if d.get("status") == "已完成"),
            "整编总数": len(archives),
            "已刊印档案": sum(1 for a in archives if a.get("status") == "已刊印"),
            "服务总数": len(services),
            "已办结服务": sum(1 for s in services if s.get("status") == "已办结"),
        },
    }


# ===== 全量跨模块聚合概览 =====
@router.get("/overview")
def cross_overview() -> dict[str, Any]:
    """跨模块总览：六条链路的关键指标汇总。"""
    stations = _rows("station_register")
    water_levels = _rows("water_level")
    flow_rates = _rows("flow_rate")
    rainfalls = _rows("rainfall_monitor")
    water_qualities = _rows("water_quality")
    sediments = _rows("sediment_test")
    warnings = _rows("flood_warning")
    telegrams = _rows("report_telegram")
    calibs = _rows("instrument_calib")
    ledger = _rows("instrument_ledger")
    groundwaters = _rows("groundwater_level")
    resources = _rows("water_resource")
    reservoirs = _rows("reservoir_oper")
    surveys = _rows("basin_survey")
    drills = _rows("emergency_drill")
    archives = _rows("hydrology_archive")
    events = _rows("pollution_event")
    budgets = _rows("expend_budget")
    services = _rows("public_service")

    return {
        "links": [
            {
                "id": "hydrology",
                "name": "水情链路",
                "path": "测站 → 水位/流量/雨量 → 洪水预警 → 报汛电报",
                "endpoint": "/api/cross/hydrology",
                "key_metrics": {
                    "测站总数": len(stations),
                    "运行中": sum(1 for s in stations if s.get("status") == "运行中"),
                    "超警戒水位": sum(1 for wl in water_levels if wl.get("status") == "超警戒"),
                    "超保证水位": sum(1 for wl in water_levels if wl.get("status") == "超保证"),
                    "已发布预警": sum(1 for fw in warnings if fw.get("status") == "已发布"),
                    "报汛总数": len(telegrams),
                },
            },
            {
                "id": "water_quality",
                "name": "水质链路",
                "path": "水质监测 → 污染事件 → 流域调查",
                "endpoint": "/api/cross/water-quality",
                "key_metrics": {
                    "采样总数": len(water_qualities),
                    "超标站点": sum(1 for q in water_qualities if q.get("status") == "超标"),
                    "污染事件": len(events),
                    "处置中": sum(1 for e in events if e.get("status") == "处置中"),
                },
            },
            {
                "id": "sediment",
                "name": "泥沙链路",
                "path": "泥沙测验 → 流量监测 → 水资源公报",
                "endpoint": "/api/cross/sediment",
                "key_metrics": {
                    "测验总数": len(sediments),
                    "已分析": sum(1 for s in sediments if s.get("status") == "已分析"),
                    "需复核": sum(1 for s in sediments if s.get("status") == "需复核"),
                },
            },
            {
                "id": "reservoir",
                "name": "水库链路",
                "path": "水库运行 → 水位监测 → 洪水预警",
                "endpoint": "/api/cross/reservoir",
                "key_metrics": {
                    "水库总数": len(reservoirs),
                    "调洪运用": sum(1 for r in reservoirs if r.get("status") == "调洪运用"),
                },
            },
            {
                "id": "groundwater",
                "name": "地下水链路",
                "path": "地下水监测 → 水资源公报 → 经费预算",
                "endpoint": "/api/cross/groundwater",
                "key_metrics": {
                    "观测总数": len(groundwaters),
                    "正常井数": sum(1 for g in groundwaters if g.get("status") == "正常"),
                    "下降显著": sum(1 for g in groundwaters if g.get("status") == "下降显著"),
                    "上升显著": sum(1 for g in groundwaters if g.get("status") == "上升显著"),
                },
            },
            {
                "id": "management",
                "name": "管理链路",
                "path": "仪器校准 + 应急演练 + 资料整编 + 公众服务",
                "endpoint": "/api/cross/management",
                "key_metrics": {
                    "仪器总数": len({d.get("设备编号") for d in ledger}),
                    "校准履历": len(calibs),
                    "应急演练": len(drills),
                    "资料整编": len(archives),
                    "公众服务": len(services),
                },
            },
        ],
        "total_records": sum([
            len(stations), len(water_levels), len(flow_rates), len(rainfalls),
            len(water_qualities), len(sediments), len(warnings), len(telegrams),
            len(calibs), len(ledger), len(groundwaters), len(resources), len(reservoirs),
            len(surveys), len(drills), len(archives), len(events), len(budgets), len(services),
        ]),
        "total_modules": len({*SEED_ROWS, "instrument_ledger"}),
    }