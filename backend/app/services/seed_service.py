from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.entities import (
    ApplicationSetting,
    Building,
    Department,
    Device,
    Floor,
    Organization,
    Role,
    User,
)


ROLE_DEFINITIONS = {
    "Administrator": {
        "description": "Full platform access across users, infrastructure, datasets, ML, and settings.",
        "permissions": [
            "dashboard:read",
            "analytics:read",
            "devices:read",
            "devices:write",
            "datasets:read",
            "datasets:write",
            "simulator:control",
            "forecasting:read",
            "forecasting:train",
            "anomalies:read",
            "anomalies:manage",
            "recommendations:read",
            "recommendations:manage",
            "alerts:read",
            "alerts:manage",
            "reports:read",
            "reports:generate",
            "users:manage",
            "settings:manage",
        ],
    },
    "Energy Manager": {
        "description": "Manage devices, analytics, recommendations, alerts, simulator, and reports.",
        "permissions": [
            "dashboard:read",
            "analytics:read",
            "devices:read",
            "devices:write",
            "datasets:read",
            "simulator:control",
            "forecasting:read",
            "anomalies:read",
            "anomalies:manage",
            "recommendations:read",
            "recommendations:manage",
            "alerts:read",
            "alerts:manage",
            "reports:read",
            "reports:generate",
        ],
    },
    "Analyst": {
        "description": "Ingest datasets, inspect analytics, train/run forecasts, and generate reports.",
        "permissions": [
            "dashboard:read",
            "analytics:read",
            "devices:read",
            "datasets:read",
            "datasets:write",
            "forecasting:read",
            "forecasting:train",
            "anomalies:read",
            "recommendations:read",
            "alerts:read",
            "reports:read",
            "reports:generate",
        ],
    },
    "Viewer": {
        "description": "Read-only access to dashboards, analytics, and reports.",
        "permissions": [
            "dashboard:read",
            "analytics:read",
            "devices:read",
            "forecasting:read",
            "anomalies:read",
            "recommendations:read",
            "alerts:read",
            "reports:read",
        ],
    },
}

DEFAULT_SETTINGS = [
    ("electricity_tariff_per_kwh", "0.14", "float", "tariff", "Assumed electricity rate (USD/kWh) for estimated savings calculations"),
    ("currency_symbol", "USD", "string", "tariff", "Display currency for estimated cost savings"),
    ("peak_demand_threshold_kw", "25.0", "float", "anomaly", "Fleet-level peak power alert threshold (kW)"),
    ("nighttime_start_hour", "23", "int", "anomaly", "Start hour (UTC/local) for inactive nighttime waste checks"),
    ("nighttime_end_hour", "5", "int", "anomaly", "End hour for inactive nighttime waste checks"),
    ("simulator_interval_seconds", "3.0", "float", "simulation", "Default interval between simulated telemetry ticks"),
    ("simulator_speed_multiplier", "1.0", "float", "simulation", "Simulation clock speed multiplier"),
    ("live_hardware_configured", "false", "bool", "streaming", "Whether physical hardware meters are configured"),
    ("live_hardware_api_key_set", "false", "bool", "security", "Whether hardware ingestion webhook secret is configured"),
    ("active_display_mode", "COMBINED", "string", "general", "Default data filter mode (HISTORICAL, SIMULATED, LIVE_HARDWARE, COMBINED)"),
]


def seed_initial_data(db: Session) -> None:
    """Idempotently seed roles, bootstrap admin user, default campus hierarchy, simulated devices, and settings."""
    settings = get_settings()

    # 1. Roles
    roles_by_name: dict[str, Role] = {}
    for role_name, meta in ROLE_DEFINITIONS.items():
        role = db.execute(select(Role).where(Role.name == role_name)).scalar_one_or_none()
        if role is None:
            role = Role(
                name=role_name,
                description=meta["description"],
                permissions_json={"permissions": meta["permissions"]},
            )
            db.add(role)
            db.flush()
        roles_by_name[role_name] = role

    # 2. Bootstrap Admin User (only if no users exist)
    existing_users = db.execute(select(User.id).limit(1)).first()
    if existing_users is None:
        admin_user = User(
            email=settings.BOOTSTRAP_ADMIN_EMAIL.lower(),
            full_name=settings.BOOTSTRAP_ADMIN_NAME,
            hashed_password=hash_password(settings.BOOTSTRAP_ADMIN_PASSWORD),
            role_id=roles_by_name["Administrator"].id,
            is_active=True,
        )
        db.add(admin_user)
        db.flush()

    # 3. Default Organization, Buildings, Floors, Departments, Simulated IoT Fleet
    org = db.execute(select(Organization).where(Organization.code == "VOLTERRA-HQ")).scalar_one_or_none()
    if org is None:
        org = Organization(
            name="Volterra Enterprise Campus",
            code="VOLTERRA-HQ",
            industry="Smart Campus & Commercial Facilities",
            timezone="UTC",
        )
        db.add(org)
        db.flush()

        buildings_spec = [
            {
                "name": "Apex Innovation Tower",
                "code": "BLD-APEX",
                "building_type": "commercial",
                "address": "100 VoltEdge Plaza, Sector A",
                "floor_area_sqm": 4200.0,
                "occupancy_capacity": 350,
                "operating_hours": "07:00-21:00",
                "floors": [
                    (1, "Lobby & Control Center", 1400.0, [("Operations Command", "DEPT-OPS", "CC-101")]),
                    (2, "Engineering & R&D", 1400.0, [("AI & Grid Labs", "DEPT-LAB", "CC-102")]),
                    (3, "Executive & Analytics", 1400.0, [("Data Science", "DEPT-DS", "CC-103")]),
                ],
            },
            {
                "name": "Nexus Precision Plant",
                "code": "BLD-NEXUS",
                "building_type": "industrial",
                "address": "240 Industrial Parkway, Sector B",
                "floor_area_sqm": 6800.0,
                "occupancy_capacity": 180,
                "operating_hours": "06:00-22:00",
                "floors": [
                    (1, "Production Bay A", 3600.0, [("Manufacturing Line", "DEPT-MFG", "CC-201")]),
                    (2, "Thermal & HVAC Utility", 3200.0, [("Facility Utilities", "DEPT-UTIL", "CC-202")]),
                ],
            },
            {
                "name": "Helios Residential Wing",
                "code": "BLD-HELIOS",
                "building_type": "residential",
                "address": "85 Campus Living Way, Sector C",
                "floor_area_sqm": 1850.0,
                "occupancy_capacity": 120,
                "operating_hours": "00:00-24:00",
                "floors": [
                    (1, "Smart Residences East", 950.0, [("Residential Block E", "DEPT-RES-E", "CC-301")]),
                    (2, "Smart Residences West", 900.0, [("Residential Block W", "DEPT-RES-W", "CC-302")]),
                ],
            },
        ]

        building_map: dict[str, Building] = {}
        dept_map: dict[str, Department] = {}
        for b_spec in buildings_spec:
            bld = Building(
                organization_id=org.id,
                name=b_spec["name"],
                code=b_spec["code"],
                building_type=b_spec["building_type"],
                address=b_spec["address"],
                floor_area_sqm=b_spec["floor_area_sqm"],
                occupancy_capacity=b_spec["occupancy_capacity"],
                operating_hours=b_spec["operating_hours"],
            )
            db.add(bld)
            db.flush()
            building_map[b_spec["code"]] = bld

            for f_num, f_name, f_area, depts in b_spec["floors"]:
                fl = Floor(building_id=bld.id, floor_number=f_num, name=f_name, area_sqm=f_area)
                db.add(fl)
                db.flush()
                for d_name, d_code, d_cc in depts:
                    dept = Department(
                        floor_id=fl.id,
                        building_id=bld.id,
                        name=d_name,
                        code=d_code,
                        cost_center=d_cc,
                    )
                    db.add(dept)
                    db.flush()
                    dept_map[d_code] = dept

        devices_spec = [
            ("SIM-MTR-001", "Apex Main Smart Meter", "smart_meter", "BLD-APEX", "DEPT-OPS", 230.0, 12000.0),
            ("SIM-HVAC-001", "Apex Chiller & HVAC Unit", "hvac_sensor", "BLD-APEX", "DEPT-LAB", 400.0, 18500.0),
            ("SIM-LGT-001", "Apex Floor 1-3 Lighting Array", "lighting_sensor", "BLD-APEX", "DEPT-DS", 230.0, 4200.0),
            ("SIM-IND-001", "Nexus CNC & Assembly Meter", "industrial_meter", "BLD-NEXUS", "DEPT-MFG", 415.0, 32000.0),
            ("SIM-BLD-001", "Nexus Main Building Sub-Station", "building_meter", "BLD-NEXUS", "DEPT-UTIL", 415.0, 26000.0),
            ("SIM-HVAC-002", "Nexus Air Handler & Compressor", "hvac_sensor", "BLD-NEXUS", "DEPT-UTIL", 400.0, 15000.0),
            ("SIM-MTR-002", "Helios Block Aggregate Meter", "smart_meter", "BLD-HELIOS", "DEPT-RES-E", 230.0, 6500.0),
            ("SIM-APP-001", "Helios Kitchen & Laundry Circuit", "appliance_sensor", "BLD-HELIOS", "DEPT-RES-W", 230.0, 3800.0),
            ("SIM-LGT-002", "Helios Corridor & Exterior Lighting", "lighting_sensor", "BLD-HELIOS", "DEPT-RES-E", 230.0, 1800.0),
        ]

        for code, name, cat, b_code, d_code, volt, rated in devices_spec:
            bld = building_map[b_code]
            dept = dept_map[d_code]
            db.add(
                Device(
                    device_code=code,
                    name=name,
                    category=cat,
                    data_origin="SIMULATED",
                    organization_id=org.id,
                    building_id=bld.id,
                    floor_id=dept.floor_id,
                    department_id=dept.id,
                    nominal_voltage_v=volt,
                    rated_power_w=rated,
                    sampling_interval_sec=3,
                    connection_status="disconnected",
                    is_enabled=True,
                    fault_mode="none",
                    metadata_json={"simulated": True, "profile": cat},
                )
            )

    # 4. Application Settings
    for key, val, vtype, cat, desc in DEFAULT_SETTINGS:
        exists = db.execute(
            select(ApplicationSetting).where(ApplicationSetting.setting_key == key)
        ).scalar_one_or_none()
        if exists is None:
            db.add(
                ApplicationSetting(
                    setting_key=key,
                    setting_value=val,
                    value_type=vtype,
                    category=cat,
                    description=desc,
                )
            )

    db.commit()
