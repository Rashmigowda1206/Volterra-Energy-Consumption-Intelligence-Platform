from __future__ import annotations

from fastapi.testclient import TestClient


def test_register_viewer_login_and_rbac(client: TestClient, admin_headers: dict[str, str]):
    # Register a new Viewer user
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "viewer1@volterra.energy", "full_name": "Viewer One", "password": "ViewerPass!123"},
    )
    assert reg.status_code == 201, reg.text
    viewer_token = reg.json()["access_token"]
    assert reg.json()["user"]["role_name"] == "Viewer"
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}

    # Viewer can read dashboard & devices
    assert client.get("/api/v1/auth/me", headers=viewer_headers).status_code == 200
    assert client.get("/api/v1/devices/", headers=viewer_headers).status_code == 200

    # Viewer is blocked from privileged mutations (403)
    assert client.post(
        "/api/v1/devices/",
        headers=viewer_headers,
        json={
            "device_code": "SIM-FORBIDDEN",
            "name": "Blocked Device",
            "category": "smart_meter",
            "building_id": 1,
        },
    ).status_code == 403
    assert client.get("/api/v1/users/", headers=viewer_headers).status_code == 403
    assert client.post("/api/v1/simulator/start", headers=viewer_headers).status_code == 403

    # Admin can create an Analyst user and view audit logs
    created = client.post(
        "/api/v1/users/",
        headers=admin_headers,
        json={
            "email": "analyst1@volterra.energy",
            "full_name": "Analyst One",
            "password": "AnalystPass!123",
            "role_name": "Analyst",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["role_name"] == "Analyst"

    logs = client.get("/api/v1/users/audit-logs", headers=admin_headers)
    assert logs.status_code == 200
    assert any(l["action"] == "user.register" for l in logs.json())

    # Invalid login fails with 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "viewer1@volterra.energy", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401
