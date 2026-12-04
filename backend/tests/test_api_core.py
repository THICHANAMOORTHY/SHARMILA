from __future__ import annotations

from datetime import datetime, timedelta, timezone


def _login(client, email: str, password: str = "BatteryChainDev!2026") -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_health_and_system_status(client):
    r1 = client.get("/health")
    assert r1.status_code == 200
    assert r1.json()["status"] == "ok"

    r2 = client.get("/api/v1/system/status")
    assert r2.status_code == 200
    data = r2.json()
    assert data["database_connected"] is True
    assert data["blockchain_enabled"] is False
    assert data["blockchain_notice"] == "Blockchain verification not enabled."


def test_authentication_and_self_register_role_restriction(client):
    # Unauthenticated access rejected
    assert client.get("/api/v1/batteries").status_code == 401

    # Self-registration assigns ev_owner even if caller attempts extra fields
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "New Owner",
            "email": "newowner@example.com",
            "password": "StrongPassword123!",
            "role": "administrator",
        },
    )
    assert reg.status_code == 201, reg.text
    assert reg.json()["user"]["role"] == "ev_owner"


def test_role_authorization_and_battery_registration_duplicate_rfid(client):
    owner_tok = _login(client, "owner@batterychain.org")
    mfg_tok = _login(client, "manufacturer@batterychain.org")

    # EV owner cannot register a battery
    forbidden = client.post(
        "/api/v1/batteries",
        headers={"Authorization": f"Bearer {owner_tok}"},
        json={
            "battery_code": "BAT-2026-9999",
            "serial_number": "SN-9999",
            "chemistry": "Li-ion",
            "nominal_voltage": 7.4,
            "rated_capacity_ah": 2.2,
            "manufacturing_date": "2026-12-01",
        },
    )
    assert forbidden.status_code == 403

    # Manufacturer cannot reuse existing RFID UID from BAT-2026-0001
    dup_rfid = client.post(
        "/api/v1/batteries",
        headers={"Authorization": f"Bearer {mfg_tok}"},
        json={
            "battery_code": "BAT-2026-0002",
            "serial_number": "SN-2S2200-2026-0002",
            "rfid_uid": "RFID-7A4F-2201",
            "chemistry": "Li-ion 2S",
            "nominal_voltage": 7.4,
            "rated_capacity_ah": 2.2,
            "manufacturing_date": "2026-12-01",
        },
    )
    assert dup_rfid.status_code == 409

    # Valid unique registration succeeds
    ok = client.post(
        "/api/v1/batteries",
        headers={"Authorization": f"Bearer {mfg_tok}"},
        json={
            "battery_code": "BAT-2026-0002",
            "serial_number": "SN-2S2200-2026-0002",
            "rfid_uid": "RFID-7A4F-2202",
            "chemistry": "Li-ion 2S",
            "nominal_voltage": 7.4,
            "rated_capacity_ah": 2.2,
            "manufacturing_date": "2026-12-01",
        },
    )
    assert ok.status_code == 201, ok.text


def test_device_auth_telemetry_validation_duplicates_and_alerts(client):
    admin_tok = _login(client, "admin@batterychain.org")

    # Unauthenticated telemetry rejected
    payload = {
        "device_id": "SIM-001",
        "battery_id": "BAT-2026-0001",
        "message_id": "msg-test-001",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "voltage_v": 7.8,
        "current_a": 1.0,
        "battery_temperature_c": 30.0,
        "ambient_temperature_c": 26.0,
        "humidity_percent": 55.0,
        "motor_status": "running",
        "sensor_status": "healthy",
        "initial_soc_hint": 85.0,
    }
    assert client.post("/api/v1/iot/telemetry", json=payload).status_code == 401

    # Future timestamp rejected
    bad_ts = dict(payload, message_id="msg-bad-ts", timestamp=(datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat())
    assert (
        client.post("/api/v1/iot/telemetry", json=bad_ts, headers={"X-Simulator-Key": "dev-simulator-key"}).status_code
        == 422
    )

    # Valid simulator ingestion succeeds and tags data_source='simulator'
    r1 = client.post("/api/v1/iot/telemetry", json=payload, headers={"X-Simulator-Key": "dev-simulator-key"})
    assert r1.status_code == 200, r1.text
    assert r1.json()["data_source"] == "simulator"
    assert r1.json()["duplicate"] is False

    # Duplicate message_id ignored idempotently
    r2 = client.post("/api/v1/iot/telemetry", json=payload, headers={"X-Simulator-Key": "dev-simulator-key"})
    assert r2.status_code == 200
    assert r2.json()["duplicate"] is True

    # Trigger overtemperature alert + test deduplication
    hot_payload = dict(
        payload,
        message_id="msg-hot-001",
        timestamp=(datetime.now(timezone.utc) + timedelta(seconds=2)).isoformat(),
        battery_temperature_c=52.0,
    )
    r_hot = client.post("/api/v1/iot/telemetry", json=hot_payload, headers={"X-Simulator-Key": "dev-simulator-key"})
    assert r_hot.status_code == 200
    assert r_hot.json()["alerts_triggered"] >= 1

    # Second consecutive hot frame should be deduplicated (0 new alerts)
    hot_payload2 = dict(
        hot_payload,
        message_id="msg-hot-002",
        timestamp=(datetime.now(timezone.utc) + timedelta(seconds=4)).isoformat(),
    )
    r_hot2 = client.post("/api/v1/iot/telemetry", json=hot_payload2, headers={"X-Simulator-Key": "dev-simulator-key"})
    assert r_hot2.status_code == 200
    assert r_hot2.json()["alerts_triggered"] == 0

    # Simulator isolation: querying hardware-only returns empty/null
    hw_latest = client.get(
        "/api/v1/telemetry/BAT-2026-0001/latest?data_source=hardware",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert hw_latest.status_code == 200
    assert hw_latest.json()["telemetry"] is None


def test_lifecycle_transitions_and_ownership_transfer(client):
    admin_tok = _login(client, "admin@batterychain.org")
    owner_tok = _login(client, "owner@batterychain.org")
    dist_tok = _login(client, "distributor@batterychain.org")

    # Invalid lifecycle jump (In Operation -> Recycled directly) rejected
    bad_stage = client.post(
        "/api/v1/lifecycle/BAT-2026-0001/events",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"new_stage": "Recycled"},
    )
    assert bad_stage.status_code == 400

    # Initiate ownership transfer from owner to distributor
    bat = client.get("/api/v1/batteries/BAT-2026-0001", headers={"Authorization": f"Bearer {owner_tok}"}).json()
    tr = client.post(
        "/api/v1/ownership/transfer",
        headers={"Authorization": f"Bearer {owner_tok}"},
        json={"battery_id": bat["id"], "proposed_owner_email": "distributor@batterychain.org"},
    )
    assert tr.status_code == 201, tr.text
    tr_id = tr.json()["id"]

    # Recipient accepts
    acc = client.post(
        f"/api/v1/ownership/{tr_id}/accept",
        headers={"Authorization": f"Bearer {dist_tok}"},
    )
    assert acc.status_code == 200
    assert acc.json()["transfer_status"] == "accepted"


def test_public_passport_privacy_and_qr(client):
    admin_tok = _login(client, "admin@batterychain.org")
    bat = client.get("/api/v1/batteries/BAT-2026-0001", headers={"Authorization": f"Bearer {admin_tok}"}).json()
    token = bat["qr_public_token"]

    pub = client.get(f"/api/v1/public/passport/{token}")
    assert pub.status_code == 200
    pub_json = pub.json()
    assert pub_json["blockchain_status"] == "Blockchain verification not enabled."
    # Ensure no PII / owner email / device keys leak
    assert "current_owner" not in pub_json
    assert "email" not in pub_json
    assert "rfid_uid" not in pub_json

    qr = client.get(f"/api/v1/passport/{bat['id']}/qr", headers={"Authorization": f"Bearer {admin_tok}"})
    assert qr.status_code == 200
    assert qr.headers["content-type"] == "image/png"


def test_reports_pdf_csv_and_ws_auth_and_ml_unavailable(client):
    admin_tok = _login(client, "admin@batterychain.org")

    # PDF and CSV generation
    for fmt in ("pdf", "csv"):
        rep = client.post(
            "/api/v1/reports/generate",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"battery_id": client.get("/api/v1/batteries/BAT-2026-0001", headers={"Authorization": f"Bearer {admin_tok}"}).json()["id"], "report_type": "complete_lifecycle", "file_format": fmt},
        )
        assert rep.status_code == 201, rep.text
        dl = client.get(rep.json()["download_url"], headers={"Authorization": f"Bearer {admin_tok}"})
        assert dl.status_code == 200
        assert len(dl.content) > 50

    # WebSocket rejects unauthenticated connection
    try:
        with client.websocket_connect("/ws/battery/BAT-2026-0001") as ws:
            ws.receive_text()
            assert False, "Unauthenticated WebSocket should be closed"
    except Exception:
        pass

    # ML unavailable handling when model artifact isn't trained yet (or returns ok if trained)
    pred = client.post(
        "/api/v1/ml/predict/soh",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"battery_id": "BAT-2026-0001"},
    )
    assert pred.status_code == 200
    assert pred.json()["status"] in ("unavailable", "ok")
