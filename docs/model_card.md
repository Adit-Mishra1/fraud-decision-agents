# Model card

- model_version: lightgbm-paysim-fraud
- model type: LightGBM gradient-boosted classifier (binary), synthetic PaySim data only
- intended use: decision-support risk scoring for a fictional fraud-investigation prototype; NOT a real bank system; LLM/agents do not execute financial action
- output: `score(txn_id) -> {score, top_features, model_version}`; `score` in [0,1]; top-5 feature contributions via LightGBM `pred_contrib`; no SHAP
- features: pre-transaction + strictly-prior-step historical aggregates; no `isFraud`/`isFlaggedFraud`; no `newbalance*`; no leakage-prone balance-derived features; no `txn_id`/`split`
- threshold: tuned on validation only; metrics on held-out chronological test; accuracy not headlined (fraud is highly imbalanced)
- chronological split: {'total': 6362620, 'train': 6082007, 'validation': 191147, 'test': 89466, 'train_positives': 5781, 'train_negatives': 6076226}
- git_sha: a3193ee200e62ef421d50729e529c0702673d4d4
- training_date_utc: 2026-12-06T17:53:44.214530+00:00
- data_hash: {'raw_csv_sha256': '16910f90577b0d981bf8ff289714510bb89bc71bff7d3f220f024e287e4eea6b', 'training_parquet_sha256': '640f41f629b903481185fd7de197fc15dcd82cfd1aca9ab36195172e8a6dacb0'}

## Measured metrics (not invented)

- train: PR-AUC=0.9330179892002646, precision=0.9584934665641814, recall=0.8628265006054315, F1=0.9081474738279472, FP=216, FN=793, TP=4988, TN=6076010, n=6082007, positives=5781
- validation: PR-AUC=0.9800273847787137, precision=0.9028309104820199, recall=1.0, F1=0.9489344591877765, FP=127, FN=0, TP=1180, TN=189840, n=191147, positives=1180
- test: PR-AUC=0.9885669011959848, precision=0.9462934947049925, recall=0.9992012779552716, F1=0.9720279720279721, FP=71, FN=1, TP=1251, TN=88143, n=89466, positives=1252

## Limitations and leakage risks

- PaySim is synthetic; simulator artifacts and leakage-prone balance fields exist; balance mismatch is not automatically fraud.
- `isFraud` appears only in TRANSFER/CASH_OUT; `isFlaggedFraud` is a separate protected annotation, not a feature.
- post-transaction `newbalanceOrig`/`newbalanceDest` and derived `orig/dest_balance_mismatch`, `orig_balance_drained`, `dest_balance_zero_after` are excluded as leakage-prone at scoring time.
- historical aggregates use only strictly earlier `step`s; PaySim has no intra-step timestamp; chronological splits used.
- ground-truth labels are protected and separate; agent-visible views expose no labels.
