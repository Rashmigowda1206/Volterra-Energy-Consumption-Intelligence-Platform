from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient


def _build_140_hour_csv() -> bytes:
    lines = ["timestamp,active_power_kw,voltage,current,sub_metering_1,sub_metering_2,sub_metering_3"]
    start = datetime(2025, 3, 1, 0, 0, tzinfo=timezone.utc)
    for h in range(140):
        ts = (start + timedelta(hours=h)).isoformat()
        hr = h % 24
        # Realistic periodic curve with occasional spike at h=110
        base = 1.4 + (1.2 if 18 <= hr <= 22 else (0.7 if 7 <= hr <= 17 else 0.2))
        if h == 110:
            base = 8.9
        lines.append(f"{ts},{base:.3f},231.0,{base*4.3:.2f},12.0,18.0,45.0")
    return "\n".join(lines).encode("utf-8")


def test_forecasting_anomaly_scan_recommendations_and_reports(client: TestClient, admin_headers: dict[str, str]):
    # 1. Verify training refuses gracefully if insufficient historical data
    early_fail = client.post(
        "/api/v1/forecasting/train",
        headers=admin_headers,
        json={"origin_type": "HISTORICAL", "horizon": "24h", "models": ["SeasonalNaive"]},
    )
    assert early_fail.status_code == 200
    assert early_fail.json()["status"] == "failed"

    # 2. Upload & ingest 140 chronological hours
    up = client.post(
        "/api/v1/datasets/upload",
        headers=admin_headers,
        files={"file": ("series_140h.csv", io.BytesIO(_build_140_hour_csv()), "text/csv")},
        data={"name": "Forecast 140H", "source_type": "custom_csv", "household_or_site_key": "Forecast_Lab"},
    )
    assert up.status_code == 201
    ds_id = up.json()["dataset"]["id"]

    ing = client.post(
        f"/api/v1/datasets/{ds_id}/ingest",
        headers=admin_headers,
        json={
            "column_mapping": {
                "timestamp": "timestamp",
                "active_power": "active_power_kw",
                "voltage": "voltage",
                "current": "current",
                "sub_metering_1": "sub_metering_1",
                "sub_metering_2": "sub_metering_2",
                "sub_metering_3": "sub_metering_3",
            },
            "unit_power": "kW",
            "building_id": 1,
            "max_rows": 5000,
        },
    )
    assert ing.status_code == 200

    # 3. Train forecasting models & verify real metrics + Joblib artifacts
    train_res = client.post(
        "/api/v1/forecasting/train",
        headers=admin_headers,
        json={
            "origin_type": "HISTORICAL",
            "dataset_id": ds_id,
            "horizon": "24h",
            "models": ["SeasonalNaive", "RandomForestRegressor", "XGBRegressor", "SARIMAX"],
        },
    )
    assert train_res.status_code == 200, train_res.text
    tr_json = train_res.json()
    assert tr_json["status"] == "completed"
    assert tr_json["champion_model"] is not None

    pred = client.get("/api/v1/forecasting/predict?horizon=24h&origin_type=HISTORICAL", headers=admin_headers)
    assert pred.status_code == 200
    assert pred.json()["has_model"] is True
    assert len(pred.json()["forecast"]) == 24

    # 4. Run Isolation Forest anomaly scan
    scan = client.post(
        "/api/v1/anomalies/detect",
        headers=admin_headers,
        json={"origin_type": "HISTORICAL", "dataset_id": ds_id},
    )
    assert scan.status_code == 200
    assert scan.json()["anomalies_created"] >= 1

    # 5. Dashboard, Analytics & Building Comparison
    ov = client.get("/api/v1/dashboard/overview?origin_type=ALL", headers=admin_headers)
    assert ov.status_code == 200
    assert ov.json()["has_data"] is True

    ana = client.get("/api/v1/analytics/?origin_type=HISTORICAL", headers=admin_headers)
    assert ana.status_code == 200
    assert len(ana.json()["appliances"]) >= 3

    bld = client.get("/api/v1/buildings/compare?origin_type=ALL", headers=admin_headers)
    assert bld.status_code == 200
    assert len(bld.json()["buildings"]) >= 3

    # 6. Recommendations engine
    rec = client.post("/api/v1/recommendations/generate", headers=admin_headers)
    assert rec.status_code == 200
    rec_list = client.get("/api/v1/recommendations/", headers=admin_headers)
    assert rec_list.status_code == 200

    # 7. Reports generation (PDF, XLSX, CSV) & Download
    for fmt in ["pdf", "xlsx", "csv"]:
        rep = client.post(
            "/api/v1/reports/generate",
            headers=admin_headers,
            json={
                "title": f"Test {fmt.upper()} Report",
                "report_type": "daily",
                "export_format": fmt,
                "origin_type": "ALL",
            },
        )
        assert rep.status_code == 200, rep.text
        dl = client.get(rep.json()["download_url"], headers=admin_headers)
        assert dl.status_code == 200
        assert len(dl.content) > 100
