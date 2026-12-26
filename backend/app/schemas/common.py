from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    permissions_json: dict[str, Any]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role_id: int
    role_name: str = ""
    permissions: list[str] = Field(default_factory=list)
    is_active: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    role_name: str = "Viewer"


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    role_name: Optional[str] = None
    is_active: Optional[bool] = None


class OrganizationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    code: str
    industry: str
    timezone: str


class BuildingCreate(BaseModel):
    organization_id: Optional[int] = None
    name: str = Field(min_length=2, max_length=150)
    code: str = Field(min_length=2, max_length=64)
    building_type: str = "commercial"
    address: str = ""
    floor_area_sqm: Optional[float] = Field(default=None, gt=0)
    occupancy_capacity: Optional[int] = Field(default=None, ge=0)
    operating_hours: str = "08:00-20:00"


class FloorCreate(BaseModel):
    building_id: int
    floor_number: int
    name: str = Field(min_length=1, max_length=120)
    area_sqm: Optional[float] = Field(default=None, gt=0)


class DepartmentCreate(BaseModel):
    floor_id: int
    building_id: int
    name: str = Field(min_length=1, max_length=120)
    code: str = Field(min_length=2, max_length=64)
    cost_center: str = ""


class DeviceCreate(BaseModel):
    device_code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=150)
    category: Literal[
        "smart_meter",
        "industrial_meter",
        "building_meter",
        "hvac_sensor",
        "lighting_sensor",
        "appliance_sensor",
    ]
    data_origin: Literal["SIMULATED", "LIVE_HARDWARE", "HISTORICAL"] = "SIMULATED"
    building_id: int
    floor_id: Optional[int] = None
    department_id: Optional[int] = None
    nominal_voltage_v: float = Field(default=230.0, gt=0, le=50000)
    rated_power_w: float = Field(default=2500.0, gt=0, le=10000000)
    sampling_interval_sec: int = Field(default=3, ge=1, le=3600)
    is_enabled: bool = True
    fault_mode: Literal["none", "spike", "night_waste", "offline"] = "none"


class DeviceUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    category: Optional[
        Literal[
            "smart_meter",
            "industrial_meter",
            "building_meter",
            "hvac_sensor",
            "lighting_sensor",
            "appliance_sensor",
        ]
    ] = None
    building_id: Optional[int] = None
    floor_id: Optional[int] = None
    department_id: Optional[int] = None
    nominal_voltage_v: Optional[float] = Field(default=None, gt=0, le=50000)
    rated_power_w: Optional[float] = Field(default=None, gt=0, le=10000000)
    sampling_interval_sec: Optional[int] = Field(default=None, ge=1, le=3600)
    connection_status: Optional[Literal["connected", "disconnected", "warning", "not_configured"]] = None
    is_enabled: Optional[bool] = None
    fault_mode: Optional[Literal["none", "spike", "night_waste", "offline"]] = None


class SimulatorConfigUpdate(BaseModel):
    speed_multiplier: Optional[float] = Field(default=None, ge=0.25, le=100.0)
    interval_seconds: Optional[float] = Field(default=None, ge=1.0, le=60.0)
    simulated_hour_override: Optional[int] = Field(default=None, ge=0, le=23)
    weekend_override: Optional[bool] = None


class SimulatorFaultRequest(BaseModel):
    device_id: int
    fault_mode: Literal["none", "spike", "night_waste", "offline"]


class DatasetIngestRequest(BaseModel):
    column_mapping: dict[str, Optional[str]]
    building_id: Optional[int] = None
    unit_power: Literal["W", "kW"] = "kW"
    date_format: Optional[str] = None
    household_or_site_key: Optional[str] = None
    max_rows: Optional[int] = Field(default=50000, ge=10, le=500000)


class ForecastTrainRequest(BaseModel):
    origin_type: Literal["HISTORICAL", "SIMULATED", "ALL"] = "HISTORICAL"
    dataset_id: Optional[int] = None
    building_id: Optional[int] = None
    horizon: Literal["1h", "6h", "24h", "7d"] = "24h"
    models: list[Literal["SeasonalNaive", "RandomForestRegressor", "XGBRegressor", "SARIMAX"]] = Field(
        default_factory=lambda: ["SeasonalNaive", "RandomForestRegressor", "XGBRegressor", "SARIMAX"]
    )


class AnomalyDetectRequest(BaseModel):
    origin_type: Literal["HISTORICAL", "SIMULATED", "ALL"] = "ALL"
    building_id: Optional[int] = None
    dataset_id: Optional[int] = None
    limit_points: int = Field(default=2000, ge=50, le=50000)


class StatusNoteRequest(BaseModel):
    status: Literal["acknowledged", "resolved", "open", "in_progress", "implemented", "dismissed"]
    note: Optional[str] = None


class ReportGenerateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    report_type: Literal[
        "daily",
        "weekly",
        "monthly",
        "building_comparison",
        "device_consumption",
        "energy_wastage",
        "forecast",
        "anomaly",
        "efficiency",
    ]
    export_format: Literal["pdf", "xlsx", "csv"] = "pdf"
    origin_type: Literal["ALL", "HISTORICAL", "SIMULATED", "LIVE_HARDWARE"] = "ALL"
    building_id: Optional[int] = None
    date_range: Literal["24h", "7d", "30d", "all"] = "all"


class HardwareReadingInput(BaseModel):
    device_code: str
    recorded_at: Optional[datetime] = None
    voltage_v: float = Field(gt=0, le=50000)
    current_a: float = Field(ge=0, le=20000)
    active_power_w: float = Field(ge=0, le=50000000)
    reactive_power_var: float = 0.0
    energy_kwh: float = Field(ge=0, le=1000000)
    power_factor: float = Field(default=0.95, ge=0.0, le=1.0)
    frequency_hz: float = Field(default=50.0, ge=40.0, le=70.0)


class SettingUpdateItem(BaseModel):
    setting_key: str
    setting_value: str
