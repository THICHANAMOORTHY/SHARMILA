from __future__ import annotations

import json
from pathlib import Path


def print_evaluation_summary() -> None:
    metrics_path = Path(__file__).resolve().parents[1] / "models" / "metrics.json"
    if not metrics_path.exists():
        print("metrics.json not found. Run train_all.py first.")
        return
    print(json.dumps(json.loads(metrics_path.read_text(encoding="utf-8")), indent=2))


if __name__ == "__main__":
    print_evaluation_summary()
