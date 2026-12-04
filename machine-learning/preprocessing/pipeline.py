from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

ML_DIR = Path(__file__).resolve().parents[1]
RAW_MANIFEST = ML_DIR / "datasets" / "raw" / "dataset_manifest.json"
PROCESSED_DIR = ML_DIR / "datasets" / "processed"

NASA_RATED_CAPACITY_AH = 2.0
NASA_EOL_CAPACITY_AH = 1.60  # 80% capacity retention reference threshold

FEATURE_NAMES: List[str] = [
    "avg_voltage_per_cell",
    "min_voltage_per_cell",
    "max_voltage_per_cell",
    "voltage_range_per_cell",
    "c_rate_mean",
    "current_std_a",
    "avg_temperature_c",
    "max_temperature_c",
    "temperature_rise_c",
    "equivalent_full_cycles",
    "energy_throughput_wh",
]


def get_dataset_root() -> Path:
    if not RAW_MANIFEST.exists():
        raise FileNotFoundError(
            "Dataset manifest missing. Run `python machine-learning/download_dataset.py` first."
        )
    manifest = json.loads(RAW_MANIFEST.read_text(encoding="utf-8"))
    root = Path(manifest["local_cache_path"])
    if not root.exists():
        raise FileNotFoundError(f"Cached dataset directory not found: {root}")
    return root


def build_cycle_dataset(force_rebuild: bool = False) -> pd.DataFrame:
    """
    Inspects NASA cleaned_dataset/metadata.csv and per-cycle CSVs to construct a clean,
    leakage-free cycle-level feature table grouped by battery_id.
    """
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out_csv = PROCESSED_DIR / "nasa_cycles_processed.csv"
    if out_csv.exists() and not force_rebuild:
        return pd.read_csv(out_csv)

    root = get_dataset_root()
    meta_path = root / "cleaned_dataset" / "metadata.csv"
    data_dir = root / "cleaned_dataset" / "data"
    meta = pd.read_csv(meta_path)

    discharge = meta[meta["type"] == "discharge"].copy()
    discharge["capacity_ah"] = pd.to_numeric(discharge["Capacity"], errors="coerce")
    discharge["ambient_temp_c"] = pd.to_numeric(discharge["ambient_temperature"], errors="coerce")
    discharge = discharge.dropna(subset=["capacity_ah", "filename"])
    # Filter physically invalid / zero-capacity aborted measurements
    discharge = discharge[(discharge["capacity_ah"] >= 0.4) & (discharge["capacity_ah"] <= 2.4)].copy()
    discharge = discharge.sort_values(["battery_id", "uid"]).reset_index(drop=True)

    rows: List[Dict[str, float | str | int]] = []
    cum_energy_by_bat: Dict[str, float] = {}
    cum_ah_by_bat: Dict[str, float] = {}
    cycle_idx_by_bat: Dict[str, int] = {}

    for _, mrow in discharge.iterrows():
        bat_id = str(mrow["battery_id"])
        csv_path = data_dir / str(mrow["filename"])
        if not csv_path.exists():
            continue
        df = pd.read_csv(csv_path)
        if df.empty or "Voltage_measured" not in df.columns or "Current_measured" not in df.columns:
            continue

        df = df.dropna(subset=["Voltage_measured", "Current_measured", "Temperature_measured", "Time"])
        df = df.drop_duplicates(subset=["Time"]).sort_values("Time")
        if len(df) < 10:
            continue

        v = df["Voltage_measured"].to_numpy(dtype=float)
        # NASA discharge current is negative; convert magnitude so positive = discharge
        i_mag = np.abs(df["Current_measured"].to_numpy(dtype=float))
        t_c = df["Temperature_measured"].to_numpy(dtype=float)
        time_s = df["Time"].to_numpy(dtype=float)

        # Compute cycle Wh and Ah via trapezoidal integration over Time (seconds)
        dt_h = np.diff(time_s, prepend=time_s[0]) / 3600.0
        dt_h = np.clip(dt_h, 0.0, 0.5)
        cycle_wh = float(np.sum(v * i_mag * dt_h))
        cycle_ah = float(np.sum(i_mag * dt_h))

        cum_energy_by_bat[bat_id] = cum_energy_by_bat.get(bat_id, 0.0) + cycle_wh
        cum_ah_by_bat[bat_id] = cum_ah_by_bat.get(bat_id, 0.0) + cycle_ah
        cycle_idx_by_bat[bat_id] = cycle_idx_by_bat.get(bat_id, 0) + 1

        cap_ah = float(mrow["capacity_ah"])
        soh_pct = (cap_ah / NASA_RATED_CAPACITY_AH) * 100.0

        rows.append(
            {
                "battery_id": bat_id,
                "uid": int(mrow["uid"]),
                "cycle_number": cycle_idx_by_bat[bat_id],
                "ambient_temp_c": float(mrow["ambient_temp_c"]) if pd.notna(mrow["ambient_temp_c"]) else 24.0,
                "avg_voltage_per_cell": float(np.mean(v)),
                "min_voltage_per_cell": float(np.min(v)),
                "max_voltage_per_cell": float(np.max(v)),
                "voltage_range_per_cell": float(np.max(v) - np.min(v)),
                "c_rate_mean": float(np.mean(i_mag) / NASA_RATED_CAPACITY_AH),
                "current_std_a": float(np.std(i_mag)),
                "avg_temperature_c": float(np.mean(t_c)),
                "max_temperature_c": float(np.max(t_c)),
                "temperature_rise_c": float(np.max(t_c) - np.min(t_c)),
                "equivalent_full_cycles": float(cum_ah_by_bat[bat_id] / NASA_RATED_CAPACITY_AH),
                "energy_throughput_wh": float(cum_energy_by_bat[bat_id]),
                "capacity_ah": cap_ah,
                "soh_percent": round(soh_pct, 4),
            }
        )

    out_df = pd.DataFrame(rows)
    out_df.to_csv(out_csv, index=False)
    return out_df


def split_by_battery(df: pd.DataFrame, test_fraction: float = 0.25, seed: int = 42) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Splits dataset strictly by battery_id to prevent cycle/window data leakage."""
    bats = sorted(df["battery_id"].unique().tolist())
    rng = np.random.default_rng(seed)
    rng.shuffle(bats)
    n_test = max(1, int(round(len(bats) * test_fraction)))
    test_bats = set(bats[:n_test])
    train_df = df[~df["battery_id"].isin(test_bats)].copy()
    test_df = df[df["battery_id"].isin(test_bats)].copy()
    return train_df, test_df
