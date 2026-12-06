"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.station_register import StationRegisterService
from app.services.water_level import WaterLevelService
from app.services.flow_rate import FlowRateService
from app.services.rainfall_monitor import RainfallMonitorService
from app.services.water_quality import WaterQualityService
from app.services.sediment_test import SedimentTestService
from app.services.flood_warning import FloodWarningService
from app.services.report_telegram import ReportTelegramService
from app.services.instrument_calib import InstrumentCalibService
from app.services.instrument_ledger import InstrumentLedgerService
from app.services.groundwater_level import GroundwaterLevelService
from app.services.water_resource import WaterResourceService
from app.services.reservoir_oper import ReservoirOperService
from app.services.basin_survey import BasinSurveyService
from app.services.emergency_drill import EmergencyDrillService
from app.services.hydrology_archive import HydrologyArchiveService
from app.services.pollution_event import PollutionEventService
from app.services.expend_budget import ExpendBudgetService
from app.services.public_service import PublicServiceService

SERVICES: dict[str, BaseModuleService] = {
    "station_register": StationRegisterService(),
    "water_level": WaterLevelService(),
    "flow_rate": FlowRateService(),
    "rainfall_monitor": RainfallMonitorService(),
    "water_quality": WaterQualityService(),
    "sediment_test": SedimentTestService(),
    "flood_warning": FloodWarningService(),
    "report_telegram": ReportTelegramService(),
    "instrument_calib": InstrumentCalibService(),
    "instrument_ledger": InstrumentLedgerService(),
    "groundwater_level": GroundwaterLevelService(),
    "water_resource": WaterResourceService(),
    "reservoir_oper": ReservoirOperService(),
    "basin_survey": BasinSurveyService(),
    "emergency_drill": EmergencyDrillService(),
    "hydrology_archive": HydrologyArchiveService(),
    "pollution_event": PollutionEventService(),
    "expend_budget": ExpendBudgetService(),
    "public_service": PublicServiceService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)
