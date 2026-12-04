from __future__ import annotations

import argparse
from pathlib import Path
from typing import List

import httpx
import pandas as pd


def replay_csv_to_api(csv_path: str, battery_id: str, api_url: str, jwt_token: str) -> dict:
    df = pd.read_csv(csv_path)
    required = {"timestamp", "voltage_v", "current_a", "battery_temperature_c"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV missing required columns: {missing}")

    points: List[dict] = []
    for _, row in df.head(500).iterrows():
        points.append(
            {
                "timestamp": str(row["timestamp"]),
                "voltage_v": float(row["voltage_v"]),
                "current_a": float(row["current_a"]),
                "battery_temperature_c": float(row["battery_temperature_c"]),
                "ambient_temperature_c": float(row.get("ambient_temperature_c", 25.0)),
                "humidity_percent": float(row.get("humidity_percent", 50.0)),
            }
        )

    resp = httpx.post(
        f"{api_url.rstrip('/')}/api/v1/replay/start",
        json={"battery_id": battery_id, "source_type": "csv", "points": points},
        headers={"Authorization": f"Bearer {jwt_token}"},
        timeout=20.0,
    )
    resp.raise_for_status()
    return resp.json()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Replay validated CSV telemetry to BatteryChain AI")
    parser.add_argument("--csv", required=True)
    parser.add_argument("--battery", default="BAT-2026-0001")
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--token", required=True)
    args = parser.parse_args()
    print(replay_csv_to_api(args.csv, args.battery, args.api_url, args.token))
