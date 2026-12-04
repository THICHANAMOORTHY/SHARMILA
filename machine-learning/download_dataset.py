from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import kagglehub

RAW_DIR = Path(__file__).resolve().parent / "datasets" / "raw"
MODELS_DIR = Path(__file__).resolve().parent / "models"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def download_nasa_dataset() -> Dict[str, Any]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    path_str = kagglehub.dataset_download("patrickfleith/nasa-battery-dataset")
    dataset_path = Path(path_str)
    print("Path to dataset files:", dataset_path)

    files_info: List[Dict[str, Any]] = []
    for file in sorted(dataset_path.rglob("*")):
        if file.is_file():
            rel = str(file.relative_to(dataset_path))
            size = file.stat().st_size
            files_info.append(
                {
                    "relative_path": rel,
                    "size_bytes": size,
                    "extension": file.suffix.lower(),
                }
            )
            if len(files_info) <= 25:
                print(file)

    manifest = {
        "dataset_name": "patrickfleith/nasa-battery-dataset",
        "source_url": "https://www.kaggle.com/datasets/patrickfleith/nasa-battery-dataset",
        "attribution": "NASA Ames Prognostics Center of Excellence (PCoE) Battery Dataset via Patrick Fleith (Kaggle)",
        "local_cache_path": str(dataset_path),
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_files": len(files_info),
        "sample_files": files_info[:50],
    }

    manifest_path = RAW_DIR / "dataset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Also expose summary to backend model directory
    (MODELS_DIR / "dataset_info.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Dataset manifest saved to {manifest_path} ({len(files_info)} files discovered).")
    return manifest


if __name__ == "__main__":
    download_nasa_dataset()
