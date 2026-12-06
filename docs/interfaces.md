# Shared interfaces (ML scorer + data views)

Scope: Tushar's ML/data outputs consumed by Adit's agent backend. **Final types and error behaviour are to be coordinated with Adit before either side finalizes dependent code.** This documents the stable boundary. `COLLABORATION_GUIDE.md` §4.3. 

## ML scoring interface

```python
def score(txn_id: int) -> dict:
    return {"score": 0.0, "top_features": [], "model_version": "..."}
```

Implemented in `scripts/train_model.py::score`. Reference implementation: `score(txn_id, analytics_db, model_path, model_version_path)`. 

**Backend must only call this interface; it must NOT import `scripts.train_model` internals, `scripts.prepare_data`, feature engineering, or the LightGBM training pipeline.** The ML scorer is a stable boundary; agent code must not import training internals. 

### `txn_id`
- Stable transaction identifier. Integer. `txn_id = ROW_NUMBER() OVER () - 1` assigned deterministically from raw CSV order (PaySim has no native key; `read_csv(..., parallel=false)`, fixed raw file). `txn_id` `0..N-1`, unique. 
- Features are read from `features` table in `data/analytics.duckdb` (label-free; no `isFraud`/`isFlaggedFraud` selected). 

### `score`
- Fraud-risk probability, **`0.0`–`1.0`**. `objective=binary`; **not** a calibrated guarantee; not an instruction to act; LLM/agents do not execute financial action; human review still applies. Deterministic for fixed model + fixed input. 

### `top_features`
- **Five** (`len == 5`) most relevant feature contributions. LightGBM **built-in `pred_contrib`**; no SHAP. 
- Each: `{"feature": <name in SAFE_FEATURES>, "contribution": <float>}`. 
- `contribution` is contribution to the **raw score (logit)**; `score` is the probability. Contributions + bias sum to raw. `num_iteration=-1` uses saved `best_iteration`. 
- Feature set (`n_features=35`, pre-transaction + strictly-prior-step history; no `isFraud`/`isFlaggedFraud`/`newbalance*`/`orig_balance_mismatch`/`dest_balance_mismatch`/`orig_balance_drained`/`dest_balance_zero_after`/`txn_id`/`split`/raw names): 

```
amount, amount_log1p, is_transfer, is_cash_out, is_payment, is_debit, is_cash_in, step, step_mod_24, step_div_24, oldbalanceOrg, oldbalanceDest, amount_to_oldbalance_org, orig_balance_zero_before, dest_balance_zero_before, dest_is_merchant, orig_prior_txn_count, orig_prior_amount_sum, orig_prior_amount_mean, orig_prior_amount_max, orig_prior_amount_min, orig_prior_step_last, orig_steps_since_last, orig_seen_before, orig_has_prior_amount, orig_amount_vs_prior_mean, dest_prior_txn_count, dest_prior_amount_sum, dest_prior_amount_mean, dest_prior_amount_max, dest_prior_amount_min, dest_prior_step_last, dest_steps_since_last, new_destination_indicator, dest_amount_vs_prior_mean
```

### `model_version`
- String from `models/model_version.json` `model_version` (`lightgbm-paysim-fraud`). 
- `models/model_version.json` records `model_version`, `model_type`, `objective`, `num_boost_round`, `best_iteration`, `early_stopping_*`, `num_leaves`, `seed`, `deterministic`, `git_sha`, `training_date_utc`, `data_hash` (`raw_csv_sha256`, `training_parquet_sha256`), `feature_names`, `n_features`, `threshold`, `threshold_tuned_on="validation"`, `metric`, `metrics`, `row_counts`, `artifact_sizes`, `alerts`, `excluded_leakage_columns`, `label_column`, `label_excluded_from_features`, `flagged_column_excluded`. 

### `threshold`
- Decision threshold tuned on **validation** only (max-F1); reported metrics on **held-out chronological test**. `pred = score >= threshold`. 

## Errors
- `UnknownTransactionID(ValueError)`. `txn_id` not an `int` (incl. `bool`/`str`), or no `features` row for `txn_id`. Predictable. 
- `ModelLoadError(RuntimeError)`. model artifact missing (`models/model.txt`), model can't be loaded by LightGBM, `model_version.json` missing/unreadable, or `pred_contrib` fails. Clear message. 
- Model-loading failure does NOT silently fall back; backend should treat as failure. 

## Data-view contracts (agent-visible; `data/analytics.duckdb`)
- `v_transactions(txn_id, step, type, amount, nameOrig, oldbalanceOrg, nameDest, oldbalanceDest)`. 
- `v_account_history(txn_id, nameOrig, step, orig_prior_txn_count, orig_prior_amount_sum, orig_prior_amount_mean, orig_prior_amount_max, orig_prior_amount_min, orig_prior_step_last, orig_steps_since_last, orig_seen_before, orig_amount_vs_prior_mean)`. 
- `v_destination_profile(txn_id, nameDest, step, dest_prior_txn_count, dest_prior_amount_sum, dest_prior_amount_mean, dest_prior_amount_max, dest_prior_amount_min, dest_prior_step_last, dest_steps_since_last, new_destination_indicator, dest_is_merchant, dest_amount_vs_prior_mean)`. 
- See `docs/analytics_schema.md`. 
- **No `isFraud` / `isFlaggedFraud`; no post-transaction `newbalance*`.** Agent-visible views only; safe SQL allowlists `v_*`, read-only, one `SELECT`. 
- `transactions`, `features`, `partitions` tables (label-free) not necessarily agent-allowlisted; agent-visible = `v_*`. 
- Protected labels separate: `data/protected/labels.parquet`, `data/protected/training.parquet`. `transactions_raw.parquet` faithful (with labels) is NOT agent-accessible. 

### `txn_id` + view schemas coordination
**Agree `txn_id` semantics + `v_*` schemas before finalizing shared contracts.** Both must agree before changing shared Pydantic schemas, analytics-view contracts, API contracts, or this scorer interface. 

## What consumers must not need
- No training scripts, feature-engineering internals, LightGBM training pipeline, or `models/` mutation. 
- `models/model.txt` + `models/model_version.json` + `data/analytics.duckdb`. 

## Model artifact handoff
- `models/model.txt`, `models/model_version.json`, `models/metrics.json`, `docs/model_card.md`. 
- gitignored; not committed. Document location, size, checksum, loading requirements; coordinate packaging for deployment. (`models/model.txt` ~7.7 KB; `artifact_sizes` in `model_version.json`.)
