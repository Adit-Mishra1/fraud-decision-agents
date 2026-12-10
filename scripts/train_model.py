from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, confusion_matrix, precision_recall_curve, precision_score, recall_score

LABEL_COLUMN = "isFraud"
FLAG_COLUMN = "isFlaggedFraud"
SPLIT_COLUMN = "split"
ID_COLUMN = "txn_id"
SEED = 42
NUM_BOOST_ROUND = 300
EARLY_STOPPING_ROUNDS = 50
HARD_NEGATIVE_SAMPLE_SIZE = 500
HARD_NEGATIVE_FLOOR = 0.5
MODEL_VERSION_NAME = "lightgbm-paysim-fraud"

SAFE_FEATURES = [
    "amount",
    "amount_log1p",
    "is_transfer",
    "is_cash_out",
    "is_payment",
    "is_debit",
    "is_cash_in",
    "step",
    "step_mod_24",
    "step_div_24",
    "oldbalanceOrg",
    "oldbalanceDest",
    "amount_to_oldbalance_org",
    "orig_balance_zero_before",
    "dest_balance_zero_before",
    "dest_is_merchant",
    "orig_prior_txn_count",
    "orig_prior_amount_sum",
    "orig_prior_amount_mean",
    "orig_prior_amount_max",
    "orig_prior_amount_min",
    "orig_prior_step_last",
    "orig_steps_since_last",
    "orig_seen_before",
    "orig_has_prior_amount",
    "orig_amount_vs_prior_mean",
    "dest_prior_txn_count",
    "dest_prior_amount_sum",
    "dest_prior_amount_mean",
    "dest_prior_amount_max",
    "dest_prior_amount_min",
    "dest_prior_step_last",
    "dest_steps_since_last",
    "new_destination_indicator",
    "dest_amount_vs_prior_mean",
]

EXCLUDED_LEAKAGE_COLUMNS = [
    "isFraud",
    "isFlaggedFraud",
    "newbalanceOrig",
    "newbalanceDest",
    "orig_balance_mismatch",
    "dest_balance_mismatch",
    "orig_balance_drained",
    "dest_balance_zero_after",
    "txn_id",
    "split",
    "nameOrig",
    "nameDest",
    "type",
]

PARAMS = {
    "objective": "binary",
    "metric": "average_precision",
    "verbosity": -1,
    "seed": SEED,
    "bagging_seed": SEED,
    "feature_fraction_seed": SEED,
    "deterministic": True,
    "force_col_wise": True,
    "num_threads": 1,
    "num_leaves": 15,
    "learning_rate": 0.05,
    "min_data_in_leaf": 20,
    "feature_fraction": 1.0,
    "bagging_fraction": 1.0,
    "feature_pre_filter": False,
    "scale_pos_weight": 1.0,
}


class UnknownTransactionID(ValueError):
    pass


class ModelLoadError(RuntimeError):
    pass


def find_repo_root(start: Path) -> Path:
    start = start.resolve()
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists() or (candidate / "COLLABORATION_GUIDE.md").exists():
            return candidate
    return start


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def git_sha(repo_root: Path) -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip() or None
    except Exception:
        return None


def file_size(path: Path) -> int:
    return path.stat().st_size if path.exists() else 0


def _clean_frame(df: pd.DataFrame) -> pd.DataFrame:
    frame = df.copy()
    for col in SAFE_FEATURES:
        if col not in frame.columns:
            frame[col] = np.nan
    frame[SAFE_FEATURES] = frame[SAFE_FEATURES].apply(pd.to_numeric, errors="coerce")
    frame[SAFE_FEATURES] = frame[SAFE_FEATURES].replace([np.inf, -np.inf], np.nan)
    return frame


def _matrix(df: pd.DataFrame) -> pd.DataFrame:
    return _clean_frame(df)[SAFE_FEATURES].astype("float64")


def _metrics(y_true: np.ndarray, scores: np.ndarray, threshold: float) -> dict:
    y_true = np.asarray(y_true, dtype=int)
    scores = np.asarray(scores, dtype=float)
    pred = (scores >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
    pr_auc = float(average_precision_score(y_true, scores)) if y_true.sum() > 0 else None
    precision = float(precision_score(y_true, pred, zero_division=0))
    recall = float(recall_score(y_true, pred, zero_division=0))
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    fp_rate = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    n = int(len(y_true))
    return {
        "n": n,
        "positives": int(y_true.sum()),
        "pr_auc": pr_auc,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "false_positive_rate": fp_rate,
        "tp": int(tp),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "confusion_matrix": {"tp": int(tp), "tn": int(tn), "fp": int(fp), "fn": int(fn)},
        "accuracy_not_headlined": float((tp + tn) / n) if n else None,
        "threshold": float(threshold),
    }


def _tune_threshold(y_val: np.ndarray, scores_val: np.ndarray) -> tuple[float, list[dict]]:
    precision, recall, thresholds = precision_recall_curve(y_val, scores_val)
    best_threshold = 0.5
    best_f1 = -1.0
    grid = []
    for i, thr in enumerate(thresholds):
        p = float(precision[i])
        r = float(recall[i])
        f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0
        grid.append({"threshold": float(thr), "precision": p, "recall": r, "f1": f1})
        if f1 > best_f1:
            best_f1 = f1
            best_threshold = float(thr)
    if not grid:
        best_threshold = 0.5
    return best_threshold, grid


def _selected_thresholds(threshold: float) -> list[float]:
    grid = {0.1, 0.25, 0.5, 0.75, 0.9, round(float(threshold), 6)}
    return sorted(t for t in grid if 0.0 <= t <= 1.0)


def _contributions(booster: lgb.Booster, x_row: pd.DataFrame, num_iteration: int = -1) -> list[dict]:
    contrib = booster.predict(x_row, pred_contrib=True, num_iteration=num_iteration)[0]
    names = list(x_row.columns)
    values = contrib[:-1]
    order = np.argsort(-np.abs(values), kind="stable")
    top = []
    for idx in order[:5]:
        top.append({
            "feature": names[int(idx)],
            "contribution": float(values[int(idx)]),
        })
    return top


def score(
    txn_id: int,
    analytics_db: Path | str,
    model_path: Path | str,
    model_version_path: Path | str,
) -> dict:
    if isinstance(txn_id, bool) or not isinstance(txn_id, int):
        raise UnknownTransactionID(f"unknown transaction id: {txn_id!r}")
    con = duckdb.connect(str(analytics_db), read_only=True)
    try:
        cols = ", ".join(['"' + c + '"' for c in SAFE_FEATURES])
        row = con.execute(
            f"SELECT {cols} FROM features WHERE {ID_COLUMN} = ?",
            [txn_id],
        ).fetchdf()
    finally:
        con.close()
    if row.empty:
        raise UnknownTransactionID(f"unknown transaction id: {txn_id}")
    x = _matrix(row)
    model_path = Path(model_path)
    model_version_path = Path(model_version_path)
    try:
        if not model_path.exists():
            raise ModelLoadError(f"model artifact not found: {model_path}")
        booster = lgb.Booster(model_file=str(model_path))
        raw_score = float(booster.predict(x)[0])
    except ModelLoadError:
        raise
    except Exception as exc:
        raise ModelLoadError(f"failed to load model artifact {model_path}: {exc}") from exc
    try:
        if not model_version_path.exists():
            raise ModelLoadError(f"model_version.json not found: {model_version_path}")
        with model_version_path.open("r", encoding="utf-8") as handle:
            model_version = json.load(handle)
    except ModelLoadError:
        raise
    except Exception as exc:
        raise ModelLoadError(f"failed to read model version {model_version_path}: {exc}") from exc
    try:
        top_features = _contributions(booster, x, num_iteration=-1)
    except Exception as exc:
        raise ModelLoadError(f"failed to compute feature contributions with {model_path}: {exc}") from exc
    return {
        "score": raw_score,
        "top_features": top_features,
        "model_version": model_version.get("model_version", MODEL_VERSION_NAME),
    }


def run(raw_csv: Path, training_parquet: Path, analytics_db: Path, models_dir: Path, docs_dir: Path) -> dict:
    models_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_parquet(training_parquet)
    for col in SAFE_FEATURES:
        if col not in df.columns:
            raise ValueError(f"missing required feature column: {col}")
    leaked = set(SAFE_FEATURES) & {LABEL_COLUMN, FLAG_COLUMN}
    assert not leaked, f"label columns cannot be features: {sorted(leaked)}"
    for excluded in ("newbalanceOrig", "newbalanceDest", "orig_balance_mismatch", "dest_balance_mismatch", "orig_balance_drained", "dest_balance_zero_after"):
        assert excluded not in SAFE_FEATURES, excluded
    assert LABEL_COLUMN not in SAFE_FEATURES and FLAG_COLUMN not in SAFE_FEATURES
    assert ID_COLUMN not in SAFE_FEATURES and SPLIT_COLUMN not in SAFE_FEATURES

    train = df[df[SPLIT_COLUMN] == "train"].reset_index(drop=True)
    validation = df[df[SPLIT_COLUMN] == "validation"].reset_index(drop=True)
    test = df[df[SPLIT_COLUMN] == "test"].reset_index(drop=True)

    x_train = _matrix(train)
    y_train = train[LABEL_COLUMN].astype(int).to_numpy()
    x_val = _matrix(validation)
    y_val = validation[LABEL_COLUMN].astype(int).to_numpy()
    x_test = _matrix(test)
    y_test = test[LABEL_COLUMN].astype(int).to_numpy()

    n_pos = int(y_train.sum())
    n_neg = int(len(y_train) - n_pos)
    params = dict(PARAMS)

    dtrain = lgb.Dataset(x_train, label=y_train, feature_name=SAFE_FEATURES)
    dval = lgb.Dataset(x_val, label=y_val, reference=dtrain, feature_name=SAFE_FEATURES)
    booster = lgb.train(
        params,
        dtrain,
        num_boost_round=NUM_BOOST_ROUND,
        valid_sets=[dval],
        valid_names=["validation"],
        callbacks=[lgb.log_evaluation(0), lgb.early_stopping(EARLY_STOPPING_ROUNDS, verbose=False)],
    )
    best_iteration = booster.best_iteration if booster.best_iteration and booster.best_iteration > 0 else NUM_BOOST_ROUND

    val_scores = booster.predict(x_val, num_iteration=best_iteration)
    test_scores = booster.predict(x_test, num_iteration=best_iteration)
    train_scores = booster.predict(x_train, num_iteration=best_iteration)

    threshold, pr_grid = _tune_threshold(y_val, val_scores)

    per_split = {
        "train": _metrics(y_train, train_scores, threshold),
        "validation": _metrics(y_val, val_scores, threshold),
        "test": _metrics(y_test, test_scores, threshold),
    }
    selected = _selected_thresholds(threshold)
    threshold_report = [
        {"split": split, **{k: v for k, v in _metrics(labels, scores, thr).items() if k in ("threshold", "precision", "recall", "f1", "fp", "fn", "tp", "tn")}}
        for thr in selected
        for split, labels, scores in (("validation", y_val, val_scores), ("test", y_test, test_scores))
    ]

    model_path = models_dir / "model.txt"
    booster.save_model(str(model_path))

    data_hash = {
        "raw_csv_sha256": sha256_file(raw_csv) if raw_csv.exists() else None,
        "training_parquet_sha256": sha256_file(training_parquet),
    }
    training_date = datetime.now(timezone.utc).isoformat()
    git = git_sha(find_repo_root(Path.cwd()))

    metrics_payload = {
        "pr_auc_validation": per_split["validation"]["pr_auc"],
        "pr_auc_test": per_split["test"]["pr_auc"],
        "threshold": threshold,
        "per_split": per_split,
        "selected_thresholds": selected,
        "threshold_report": threshold_report,
        "pr_curve_validation": pr_grid,
        "not_headlining_accuracy": True,
        "positives_train": n_pos,
        "negatives_train": n_neg,
        "scale_pos_weight": params["scale_pos_weight"],
        "best_iteration": int(best_iteration),
        "num_boost_round_max": NUM_BOOST_ROUND,
        "early_stopping_rounds": EARLY_STOPPING_ROUNDS,
        "early_stopping_on": "validation",
        "metric": params["metric"],
    }

    version_payload = {
        "model_version": MODEL_VERSION_NAME,
        "model_type": "LightGBM gradient-boosted classifier (binary)",
        "objective": params["objective"],
        "num_boost_round": NUM_BOOST_ROUND,
        "best_iteration": int(best_iteration),
        "early_stopping_rounds": EARLY_STOPPING_ROUNDS,
        "early_stopping_on": "validation",
        "num_leaves": params["num_leaves"],
        "seed": SEED,
        "deterministic": True,
        "git_sha": git,
        "training_date_utc": training_date,
        "data_hash": data_hash,
        "feature_names": SAFE_FEATURES,
        "n_features": len(SAFE_FEATURES),
        "excluded_leakage_columns": EXCLUDED_LEAKAGE_COLUMNS,
        "label_column": LABEL_COLUMN,
        "label_excluded_from_features": True,
        "flagged_column_excluded": FLAG_COLUMN,
        "split_column": SPLIT_COLUMN,
        "threshold": threshold,
        "threshold_tuned_on": "validation",
        "feature_contributions": "lightgbm built-in pred_contrib; no SHAP",
        "metrics": metrics_payload,
        "row_counts": {
            "total": int(len(df)),
            "train": int(len(train)),
            "validation": int(len(validation)),
            "test": int(len(test)),
            "train_positives": n_pos,
            "train_negatives": n_neg,
        },
    }

    version_path = models_dir / "model_version.json"
    version_path.write_text(json.dumps(version_payload, indent=2, default=str))

    alerts = _generate_alerts(
        df=df,
        scores_full=None,
        booster=booster,
        threshold=threshold,
        models_dir=models_dir,
        num_iteration=int(best_iteration),
    )

    sizes = {
        "model_artifact": str(model_path),
        "model_artifact_bytes": file_size(model_path),
        "model_artifact_sha256": sha256_file(model_path),
        "model_version_json_bytes": file_size(version_path),
        "analytics_db_bytes": file_size(analytics_db),
        "training_parquet_bytes": file_size(training_parquet),
        "raw_csv_bytes": file_size(raw_csv),
    }
    version_payload["artifact_sizes"] = sizes
    version_payload["alerts"] = alerts["summary"]
    version_path.write_text(json.dumps(version_payload, indent=2, default=str))

    (docs_dir / "model_card.md").write_text(_model_card(version_payload, per_split))

    summary = {
        "model_artifact": str(model_path),
        "model_version_json": str(version_path),
        "model_card": str(docs_dir / "model_card.md"),
        "threshold": threshold,
        "pr_auc_validation": per_split["validation"]["pr_auc"],
        "pr_auc_test": per_split["test"]["pr_auc"],
        "per_split": per_split,
        "alerts": alerts["summary"],
        "artifact_sizes": sizes,
        "row_counts": version_payload["row_counts"],
    }
    (models_dir / "metrics.json").write_text(json.dumps(summary, indent=2, default=str))
    return summary


def _generate_alerts(df: pd.DataFrame, scores_full: object, booster: lgb.Booster, threshold: float, models_dir: Path, num_iteration: int = -1) -> dict:
    eligible_mask = df["type"].isin(["TRANSFER", "CASH_OUT"]) if "type" in df.columns else pd.Series(True, index=df.index)
    eligible = df[eligible_mask].reset_index(drop=True)
    x = _matrix(eligible)
    scores = booster.predict(x, num_iteration=num_iteration) if len(eligible) else np.array([])

    work = eligible.copy()
    work["score"] = scores
    y = work[LABEL_COLUMN].astype(int).to_numpy() if LABEL_COLUMN in work.columns else np.zeros(len(work), dtype=int)

    alerted_mask = work["score"].to_numpy() >= threshold
    alerts_df = work[alerted_mask].copy()

    rng = np.random.default_rng(SEED)
    hard_mask = (~alerted_mask) & (y == 0) & (work["score"].to_numpy() >= HARD_NEGATIVE_FLOOR)
    hard_idx = np.flatnonzero(hard_mask)
    if len(hard_idx) > HARD_NEGATIVE_SAMPLE_SIZE:
        chosen = rng.choice(hard_idx, size=HARD_NEGATIVE_SAMPLE_SIZE, replace=False)
    else:
        chosen = hard_idx
    hard_negatives_df = work.iloc[np.sort(chosen)].copy()

    combined = pd.concat(
        [alerts_df.assign(alert_type="model_threshold"), hard_negatives_df.assign(alert_type="hard_negative_sample")],
        ignore_index=True,
    )

    keep = [ID_COLUMN, "step", "type", "amount", "score", SPLIT_COLUMN, "alert_type"]
    keep = [c for c in keep if c in combined.columns]
    combined_out = combined[keep]
    alerts_only_out = alerts_df[[c for c in keep if c in alerts_df.columns]]
    hard_out = hard_negatives_df[[c for c in keep if c in hard_negatives_df.columns]]

    alerts_path = models_dir / "alerts.parquet"
    hard_path = models_dir / "hard_negatives.parquet"
    combined_path = models_dir / "alerts_with_hard_negatives.parquet"
    alerts_only_out.to_parquet(alerts_path, index=False)
    hard_out.to_parquet(hard_path, index=False)
    combined_out.to_parquet(combined_path, index=False)

    n_alerts = int(len(alerts_df))
    alert_fraud = int(alerts_df[LABEL_COLUMN].sum()) if LABEL_COLUMN in alerts_df.columns and n_alerts else 0
    hard_fraud = int(hard_negatives_df[LABEL_COLUMN].sum()) if LABEL_COLUMN in hard_negatives_df.columns and len(hard_negatives_df) else 0
    summary = {
        "eligible_rows": int(len(eligible)),
        "model_threshold": float(threshold),
        "alert_count": n_alerts,
        "fraud_among_alerts": alert_fraud,
        "fraud_prevalence_among_alerts": (alert_fraud / n_alerts) if n_alerts else 0.0,
        "hard_negative_count": int(len(hard_negatives_df)),
        "hard_negative_fraud_count": hard_fraud,
        "hard_negative_sample_size": HARD_NEGATIVE_SAMPLE_SIZE,
        "hard_negative_floor": HARD_NEGATIVE_FLOOR,
        "combined_count": int(len(combined)),
        "alerts_parquet_bytes": file_size(alerts_path),
        "hard_negatives_parquet_bytes": file_size(hard_path),
        "combined_parquet_bytes": file_size(combined_path),
        "eligible_types": ["TRANSFER", "CASH_OUT"],
    }
    return {"summary": summary, "alerts": alerts_only_out, "hard_negatives": hard_out, "combined": combined_out}


def _model_card(version_payload: dict, per_split: dict) -> str:
    lines = []
    lines.append("# Model card")
    lines.append("")
    lines.append(f"- model_version: {version_payload['model_version']}")
    lines.append("- model type: LightGBM gradient-boosted classifier (binary), synthetic PaySim data only")
    lines.append("- intended use: decision-support risk scoring for a fictional fraud-investigation prototype; NOT a real bank system; LLM/agents do not execute financial action")
    lines.append("- output: `score(txn_id) -> {score, top_features, model_version}`; `score` in [0,1]; top-5 feature contributions via LightGBM `pred_contrib`; no SHAP")
    lines.append("- features: pre-transaction + strictly-prior-step historical aggregates; no `isFraud`/`isFlaggedFraud`; no `newbalance*`; no leakage-prone balance-derived features; no `txn_id`/`split`")
    lines.append("- threshold: tuned on validation only; metrics on held-out chronological test; accuracy not headlined (fraud is highly imbalanced)")
    lines.append(f"- chronological split: {version_payload['row_counts']}")
    lines.append(f"- git_sha: {version_payload['git_sha']}")
    lines.append(f"- training_date_utc: {version_payload['training_date_utc']}")
    lines.append(f"- data_hash: {version_payload['data_hash']}")
    lines.append("")
    lines.append("## Measured metrics (not invented)")
    lines.append("")
    for split, m in per_split.items():
        lines.append(f"- {split}: PR-AUC={m['pr_auc']}, precision={m['precision']}, recall={m['recall']}, F1={m['f1']}, FP={m['fp']}, FN={m['fn']}, TP={m['tp']}, TN={m['tn']}, n={m['n']}, positives={m['positives']}")
    lines.append("")
    lines.append("## Limitations and leakage risks")
    lines.append("")
    lines.append("- PaySim is synthetic; simulator artifacts and leakage-prone balance fields exist; balance mismatch is not automatically fraud.")
    lines.append("- `isFraud` appears only in TRANSFER/CASH_OUT; `isFlaggedFraud` is a separate protected annotation, not a feature.")
    lines.append("- post-transaction `newbalanceOrig`/`newbalanceDest` and derived `orig/dest_balance_mismatch`, `orig_balance_drained`, `dest_balance_zero_after` are excluded as leakage-prone at scoring time.")
    lines.append("- historical aggregates use only strictly earlier `step`s; PaySim has no intra-step timestamp; chronological splits used.")
    lines.append("- ground-truth labels are protected and separate; agent-visible views expose no labels.")
    return "\n".join(lines) + "\n"


def main() -> None:
    repo_root = find_repo_root(Path.cwd())
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, default=repo_root / "data" / "raw" / "PS_20174392719_1491204439457_log.csv")
    parser.add_argument("--training", type=Path, default=repo_root / "data" / "protected" / "training.parquet")
    parser.add_argument("--analytics", type=Path, default=repo_root / "data" / "analytics.duckdb")
    parser.add_argument("--models", type=Path, default=repo_root / "models")
    parser.add_argument("--docs", type=Path, default=repo_root / "docs")
    args = parser.parse_args()
    summary = run(args.raw, args.training, args.analytics, args.models, args.docs)
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
