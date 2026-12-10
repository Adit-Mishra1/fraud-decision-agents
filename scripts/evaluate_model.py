from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import lightgbm as lgb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.train_model import LABEL_COLUMN, SPLIT_COLUMN, _matrix, _metrics

MODEL_VERSION_NAME = "lightgbm-paysim-fraud"


def find_repo_root(start: Path) -> Path:
    start = start.resolve()
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists() or (candidate / "COLLABORATION_GUIDE.md").exists():
            return candidate
    return start


def evaluate(model_path: Path, training_parquet: Path, threshold: float, model_version_name: str) -> dict:
    df = pd.read_parquet(training_parquet)
    booster = lgb.Booster(model_file=str(model_path))
    per_split = {}
    for split in ("train", "validation", "test"):
        part = df[df[SPLIT_COLUMN] == split].reset_index(drop=True)
        if len(part) == 0:
            continue
        x = _matrix(part)
        y = part[LABEL_COLUMN].astype(int).to_numpy()
        scores = booster.predict(x)
        per_split[split] = _metrics(y, scores, threshold)
    return {
        "model": str(model_path),
        "model_version": model_version_name,
        "threshold": float(threshold),
        "n_features": len(booster.feature_name()),
        "num_trees": booster.num_trees(),
        "per_split": per_split,
    }


def main() -> None:
    repo_root = find_repo_root(Path.cwd())
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, default=repo_root / "models" / "model.txt")
    parser.add_argument("--training", type=Path, default=repo_root / "data" / "protected" / "training.parquet")
    parser.add_argument("--model-version", type=Path, default=repo_root / "models" / "model_version.json")
    parser.add_argument("--threshold", type=float, default=None)
    args = parser.parse_args()

    model_version_name = MODEL_VERSION_NAME
    threshold = args.threshold
    if args.model_version.exists():
        with args.model_version.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        model_version_name = payload.get("model_version", model_version_name)
        if threshold is None:
            threshold = payload.get("threshold", 0.5)
    if threshold is None:
        threshold = 0.5

    result = evaluate(args.model, args.training, float(threshold), model_version_name)
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
