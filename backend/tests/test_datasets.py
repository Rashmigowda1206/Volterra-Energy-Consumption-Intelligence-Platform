from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

import openpyxl
from fastapi.testclient import TestClient


def _build_uci_sample_csv(hours: int = 4) -> bytes:
    lines = ["Date;Time;Global_active_power;Global_reactive_power;Voltage;Global_intensity;Sub_metering_1;Sub_metering_2;Sub_metering_3"]
    start = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
    total_mins = hours * 60
    for i in range(total_mins):
        dt = start + timedelta(minutes=i)
        d_str = dt.strftime("%d/%m/%Y")
        t_str = dt.strftime("%H:%M:%S")
        if i == 10:
            # Missing UCI '?' marker
            lines.append(f"{d_str};{t_str};?;0.100;235.0;?;0;0;0")
            continue
        if i == 20:
            # Invalid negative power
            lines.append(f"{d_str};{t_str};-1.500;0.100;235.0;6.0;0;0;0")
            continue
        pwr = 1.2 + 0.8 * ((dt.hour % 24) / 24.0)
        lines.append(f"{d_str};{t_str};{pwr:.3f};0.120;234.50;{pwr*4.2:.2f};1.0;2.0;5.0")
        if i == 15:
            # Duplicate timestamp row
            lines.append(f"{d_str};{t_str};{pwr:.3f};0.120;234.50;{pwr*4.2:.2f};1.0;2.0;5.0")
    return "\n".join(lines).encode("utf-8")


def test_csv_and_excel_upload_validation_and_deletion(client: TestClient, admin_headers: dict[str, str]):
    csv_bytes = _build_uci_sample_csv(hours=3)
    upload = client.post(
        "/api/v1/datasets/upload",
        headers=admin_headers,
        files={"file": ("uci_sample.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"name": "Test UCI Sample", "source_type": "uci_household", "household_or_site_key": "Test_Site_A"},
    )
    assert upload.status_code == 201, upload.text
    payload = upload.json()
    ds_id = payload["dataset"]["id"]
    rec_map = payload["preview"]["recommended_mapping"]
    assert rec_map["date"] == "Date"
    assert rec_map["time"] == "Time"
    assert rec_map["active_power"] == "Global_active_power"

    # Ingest with quality audit checks
    ingest = client.post(
        f"/api/v1/datasets/{ds_id}/ingest",
        headers=admin_headers,
        json={
            "column_mapping": {
                "date": "Date",
                "time": "Time",
                "active_power": "Global_active_power",
                "reactive_power": "Global_reactive_power",
                "voltage": "Voltage",
                "current": "Global_intensity",
                "sub_metering_1": "Sub_metering_1",
                "sub_metering_2": "Sub_metering_2",
                "sub_metering_3": "Sub_metering_3",
            },
            "unit_power": "kW",
            "household_or_site_key": "Test_Site_A",
            "max_rows": 5000,
        },
    )
    assert ingest.status_code == 200, ingest.text
    ires = ingest.json()
    assert ires["duplicates_removed"] == 1
    assert ires["invalid_rows_rejected"] >= 2
    assert ires["rows_inserted"] == 178  # 180 mins - 1 missing - 1 negative

    # Deletion requires confirm=true
    assert client.delete(f"/api/v1/datasets/{ds_id}", headers=admin_headers).status_code == 400
    deleted = client.delete(f"/api/v1/datasets/{ds_id}?confirm=true", headers=admin_headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True

    # Excel upload preview test
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["timestamp", "power_w", "voltage_v"])
    ws.append(["2025-02-01T10:00:00Z", 1450.0, 231.2])
    ws.append(["2025-02-01T10:15:00Z", 1620.0, 230.8])
    xls_buf = io.BytesIO()
    wb.save(xls_buf)
    xls_buf.seek(0)

    xls_up = client.post(
        "/api/v1/datasets/upload",
        headers=admin_headers,
        files={"file": ("refit_sample.xlsx", xls_buf, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"name": "Excel Test", "source_type": "custom_excel", "household_or_site_key": "Excel_House"},
    )
    assert xls_up.status_code == 201, xls_up.text
    xls_id = xls_up.json()["dataset"]["id"]
    assert xls_up.json()["preview"]["recommended_mapping"]["detected_unit_power"] == "W"
    client.delete(f"/api/v1/datasets/{xls_id}?confirm=true", headers=admin_headers)
