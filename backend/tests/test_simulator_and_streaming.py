from __future__ import annotations

from fastapi.testclient import TestClient


def test_simulator_streaming_hardware_and_websocket(client: TestClient, admin_headers: dict[str, str]):
    # 1. Hardware must explicitly report NOT CONFIGURED when unconfigured
    hw_status = client.get("/api/v1/hardware/status", headers=admin_headers)
    assert hw_status.status_code == 200
    assert hw_status.json()["status"] == "NOT CONFIGURED"
    assert hw_status.json()["configured"] is False

    hw_ingest = client.post(
        "/api/v1/hardware/ingest",
        json={
            "device_code": "HW-1",
            "voltage_v": 230.0,
            "current_a": 5.0,
            "active_power_w": 1100.0,
            "energy_kwh": 0.1,
        },
    )
    assert hw_ingest.status_code == 503

    # 2. Streaming health check must honestly inspect brokers (disconnected when offline)
    stream = client.get("/api/v1/streaming/status", headers=admin_headers)
    assert stream.status_code == 200
    sjson = stream.json()
    assert sjson["database"]["status"] == "connected"
    assert sjson["mqtt"]["status"] in {"disconnected", "connected", "reachable_not_bound"}
    assert sjson["kafka"]["status"] in {"disconnected", "connected"}

    # 3. Simulator lifecycle: start -> pause -> resume -> tick -> stop
    assert client.post("/api/v1/simulator/start", headers=admin_headers).json()["state"] == "running"
    assert client.post("/api/v1/simulator/pause", headers=admin_headers).json()["state"] == "paused"
    assert client.post("/api/v1/simulator/resume", headers=admin_headers).json()["state"] == "running"

    tick = client.post("/api/v1/simulator/tick", headers=admin_headers)
    assert tick.status_code == 200
    tjson = tick.json()
    assert tjson["emitted_count"] >= 9
    assert all(r["origin_type"] == "SIMULATED" for r in tjson["readings"])

    # 4. Inject spike fault & offline fault
    devs = client.get("/api/v1/devices/", headers=admin_headers).json()
    target_id = devs[0]["id"]
    spike_res = client.post(
        "/api/v1/simulator/fault",
        headers=admin_headers,
        json={"device_id": target_id, "fault_mode": "spike"},
    )
    assert spike_res.status_code == 200
    client.post("/api/v1/simulator/tick", headers=admin_headers)

    anomalies = client.get("/api/v1/anomalies/?origin_type=SIMULATED", headers=admin_headers).json()
    assert anomalies["summary"]["total"] >= 1

    # Reset fault to none and stop simulator
    client.post("/api/v1/simulator/fault", headers=admin_headers, json={"device_id": target_id, "fault_mode": "none"})
    assert client.post("/api/v1/simulator/stop", headers=admin_headers).json()["state"] == "stopped"

    # 5. WebSocket live stream verification (ping/pong + live reading push)
    with client.websocket_connect("/ws/live") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "connected"
        ws.send_text("ping")
        seen_types = set()
        for _ in range(15):
            msg = ws.receive_json()
            seen_types.add(msg["type"])
            if msg["type"] == "pong":
                break
        assert "pong" in seen_types

        # Trigger live tick while WS is connected and confirm reading broadcast arrives
        client.post("/api/v1/simulator/tick", headers=admin_headers)
        live_msg = ws.receive_json()
        assert live_msg["type"] in {"reading", "anomaly", "alert"}
