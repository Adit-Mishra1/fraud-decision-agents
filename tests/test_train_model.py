from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.prepare_data import EXPECTED_RAW_COLUMNS, run as prepare_run
from scripts.train_model import LABEL_COLUMN, FLAG_COLUMN, SAFE_FEATURES, ModelLoadError, UnknownTransactionID, run as train_run, score

HEADER = ",".join(EXPECTED_RAW_COLUMNS)

RAW_ROWS = []
for step in range(1, 31):
    RAW_ROWS.append(f"{step},PAYMENT,100.0,C{step},1000.0,900.0,M{step},0.0,100.0,0,0")
    RAW_ROWS.append(f"{step},CASH_OUT,50.0,C{step},1000.0,950.0,Cx{step},10.0,10.0,0,0")
for step in (5, 10, 15, 20, 25, 30):
    RAW_ROWS.append(f"{step},TRANSFER,900.0,C{step},950.0,0.0,Cx{step},0.0,950.0,1,0")


def build(tmp_path: Path):
    raw = tmp_path / "raw.csv"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text(HEADER + "\n" + "\n".join(RAW_ROWS) + "\n")
    prep = tmp_path / "prep"
    prepare_run(raw, prep / "data", prep / "docs")
    training = prep / "data" / "protected" / "training.parquet"
    analytics = prep / "data" / "analytics.duckdb"
    models = tmp_path / "models"
    docs = tmp_path / "docs"
    train_run(raw, training, analytics, models, docs)
    return raw, analytics, models, docs


def test_labels_are_not_features():
    assert LABEL_COLUMN not in SAFE_FEATURES
    assert FLAG_COLUMN not in SAFE_FEATURES
    for excluded in ("newbalanceOrig", "newbalanceDest", "orig_balance_mismatch", "dest_balance_mismatch", "orig_balance_drained", "dest_balance_zero_after", "txn_id", "split", "nameOrig", "nameDest"):
        assert excluded not in SAFE_FEATURES, excluded


def test_training_and_deterministic_scoring_and_unknown_id(tmp_path):
    raw, analytics, models, docs = build(tmp_path)
    model_path = models / "model.txt"
    version_path = models / "model_version.json"
    assert model_path.exists()
    assert version_path.exists()
    assert (models / "metrics.json").exists()
    assert (docs / "model_card.md").exists()
    assert (models / "alerts.parquet").exists()
    assert (models / "hard_negatives.parquet").exists()
    assert (models / "alerts_with_hard_negatives.parquet").exists()

    a = score(0, analytics, model_path, version_path)
    b = score(0, analytics, model_path, version_path)
    assert a == b
    assert set(a.keys()) == {"score", "top_features", "model_version"}
    assert 0.0 <= a["score"] <= 1.0
    assert len(a["top_features"]) == 5
    assert all(set(t.keys()) == {"feature", "contribution"} for t in a["top_features"])
    assert all(t["feature"] in SAFE_FEATURES for t in a["top_features"])

    n = len(RAW_ROWS)
    for bad in (n + 100, -1, 10**12):
        with pytest.raises(UnknownTransactionID):
            score(bad, analytics, model_path, version_path)
    with pytest.raises(UnknownTransactionID):
        score("not-an-int", analytics, model_path, version_path)
    with pytest.raises(UnknownTransactionID):
        score(True, analytics, model_path, version_path)


def test_model_loading_failure(tmp_path):
    raw, analytics, models, docs = build(tmp_path)
    model_path = models / "model.txt"
    version_path = models / "model_version.json"
    with pytest.raises(ModelLoadError):
        score(0, analytics, tmp_path / "does_not_exist.txt", version_path)
    with pytest.raises(ModelLoadError):
        score(0, analytics, model_path, tmp_path / "does_not_exist.json")
    bad = tmp_path / "bad.txt"
    bad.write_text("not a lightgbm model")
    with pytest.raises(ModelLoadError):
        score(0, analytics, bad, version_path)
    bad_version = tmp_path / "bad_version.json"
    bad_version.write_text("{ not json")
    with pytest.raises(ModelLoadError):
        score(0, analytics, model_path, bad_version)


def test_model_version_payload(tmp_path):
    raw, analytics, models, docs = build(tmp_path)
    import json
    mv = json.loads((models / "model_version.json").read_text())
    for key in ("model_version", "git_sha", "training_date_utc", "data_hash", "metrics", "feature_names", "threshold", "artifact_sizes", "alerts"):
        assert key in mv, key
    assert mv["label_excluded_from_features"] is True
    assert mv["data_hash"]["training_parquet_sha256"]
    assert mv["threshold_tuned_on"] == "validation"
    assert "SHAP" in mv["feature_contributions"] or "pred_contrib" in mv["feature_contributions"]
    assert LABEL_COLUMN not in mv["feature_names"] and FLAG_COLUMN not in mv["feature_names"]
    metrics = mv["metrics"]
    assert metrics["not_headlining_accuracy"] is True
    for split in ("train", "validation", "test"):
        assert "pr_auc" in metrics["per_split"][split]
        assert "precision" in metrics["per_split"][split]
        assert "recall" in metrics["per_split"][split]
        assert "confusion_matrix" in metrics["per_split"][split]
    assert "fraud_prevalence_among_alerts" in mv["alerts"]
    assert "alert_count" in mv["alerts"]
