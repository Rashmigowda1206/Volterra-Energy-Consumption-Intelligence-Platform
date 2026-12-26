from __future__ import annotations

from unittest.mock import patch

from app.streaming import worker


def test_mqtt_to_kafka_worker_pipeline(admin_headers, client):
    """Verify MQTT callback -> Kafka producer topic routing -> Kafka consumer -> DB persistence."""
    devs = client.get("/api/v1/devices/", headers=admin_headers).json()
    device_code = devs[0]["device_code"]

    sample_payload = {
        "device_code": device_code,
        "origin_type": "SIMULATED",
        "voltage_v": 231.5,
        "current_a": 6.4,
        "active_power_w": 1410.0,
        "reactive_power_var": 320.0,
        "energy_kwh": 0.012,
        "power_factor": 0.96,
        "frequency_hz": 50.0,
    }

    with patch("app.streaming.worker.kafka_pipeline.publish") as mock_pub:
        worker.on_mqtt_telemetry(f"volterra/devices/{device_code}/telemetry", sample_payload)
        mock_pub.assert_called_once()
        args, kwargs = mock_pub.call_args
        assert args[0] == "energy.raw.readings"
        assert args[1]["device_code"] == device_code

    # Simulate Kafka consumer handling the raw message into DB
    worker.on_kafka_raw_reading(dict(sample_payload))
    detail = client.get(f"/api/v1/devices/{devs[0]['id']}", headers=admin_headers)
    assert detail.status_code == 200
    assert detail.json()["summary"]["reading_count"] >= 1
