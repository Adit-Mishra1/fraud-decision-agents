from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb

RAW_CSV_NAME = "PS_20174392719_1491204439457_log.csv"
LABEL_COLUMNS = ("isFraud", "isFlaggedFraud")
TRAIN_FRACTION = 0.70
VALIDATION_FRACTION = 0.15

EXPECTED_RAW_COLUMNS = [
    "step", "type", "amount", "nameOrig", "oldbalanceOrg", "newbalanceOrig",
    "nameDest", "oldbalanceDest", "newbalanceDest", "isFraud", "isFlaggedFraud",
]
ALLOWED_TYPES = ("CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER")

CSV_COLUMNS = (
    "{'step': 'BIGINT', 'type': 'VARCHAR', 'amount': 'DOUBLE', 'nameOrig': 'VARCHAR', "
    "'oldbalanceOrg': 'DOUBLE', 'newbalanceOrig': 'DOUBLE', 'nameDest': 'VARCHAR', "
    "'oldbalanceDest': 'DOUBLE', 'newbalanceDest': 'DOUBLE', 'isFraud': 'BIGINT', 'isFlaggedFraud': 'BIGINT'}"
)

FEATURES_SQL = """
CREATE OR REPLACE TABLE features AS
WITH base AS (
  SELECT
    t.*,
    LN(1 + amount) AS amount_log1p,
    (type = 'TRANSFER') AS is_transfer,
    (type = 'CASH_OUT') AS is_cash_out,
    (type = 'PAYMENT') AS is_payment,
    (type = 'DEBIT') AS is_debit,
    (type = 'CASH_IN') AS is_cash_in,
    (step % 24) AS step_mod_24,
    (step // 24) AS step_div_24,
    amount / NULLIF(oldbalanceOrg, 0) AS amount_to_oldbalance_org,
    (oldbalanceOrg = 0) AS orig_balance_zero_before,
    (oldbalanceDest = 0) AS dest_balance_zero_before,
    (newbalanceOrig = 0 AND oldbalanceOrg > 0) AS orig_balance_drained,
    (newbalanceDest = 0) AS dest_balance_zero_after,
    STARTS_WITH(nameDest, 'M') AS dest_is_merchant,
    (ABS(oldbalanceOrg - amount - newbalanceOrig) > 0.01) AS orig_balance_mismatch,
    (ABS(oldbalanceDest + amount - newbalanceDest) > 0.01) AS dest_balance_mismatch
  FROM transactions t
),
windowed AS (
  SELECT
    base.*,
    COUNT(*) OVER w_orig AS orig_prior_txn_count,
    COALESCE(SUM(amount) OVER w_orig, 0) AS orig_prior_amount_sum,
    AVG(amount) OVER w_orig AS orig_prior_amount_mean,
    MAX(amount) OVER w_orig AS orig_prior_amount_max,
    MIN(amount) OVER w_orig AS orig_prior_amount_min,
    MAX(step) OVER w_orig AS orig_prior_step_last,
    step - MAX(step) OVER w_orig AS orig_steps_since_last,
    COUNT(*) OVER w_dest AS dest_prior_txn_count,
    COALESCE(SUM(amount) OVER w_dest, 0) AS dest_prior_amount_sum,
    AVG(amount) OVER w_dest AS dest_prior_amount_mean,
    MAX(amount) OVER w_dest AS dest_prior_amount_max,
    MIN(amount) OVER w_dest AS dest_prior_amount_min,
    MAX(step) OVER w_dest AS dest_prior_step_last,
    step - MAX(step) OVER w_dest AS dest_steps_since_last
  FROM base
  WINDOW
    w_orig AS (PARTITION BY nameOrig ORDER BY step RANGE BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING),
    w_dest AS (PARTITION BY nameDest ORDER BY step RANGE BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
)
SELECT
  windowed.*,
  (orig_prior_txn_count > 0) AS orig_seen_before,
  (orig_prior_amount_mean IS NOT NULL AND orig_prior_amount_mean > 0) AS orig_has_prior_amount,
  CASE WHEN orig_prior_amount_mean > 0 THEN amount / orig_prior_amount_mean END AS orig_amount_vs_prior_mean,
  (dest_prior_txn_count = 0) AS new_destination_indicator,
  CASE WHEN dest_prior_amount_mean > 0 THEN amount / dest_prior_amount_mean END AS dest_amount_vs_prior_mean
FROM windowed
"""

VIEWS_SQL = """
CREATE OR REPLACE VIEW v_transactions AS
SELECT txn_id, step, type, amount, nameOrig, oldbalanceOrg, nameDest, oldbalanceDest
FROM transactions;

CREATE OR REPLACE VIEW v_account_history AS
SELECT
  txn_id, nameOrig, step,
  orig_prior_txn_count, orig_prior_amount_sum, orig_prior_amount_mean,
  orig_prior_amount_max, orig_prior_amount_min, orig_prior_step_last,
  orig_steps_since_last, orig_seen_before, orig_amount_vs_prior_mean
FROM features;

CREATE OR REPLACE VIEW v_destination_profile AS
SELECT
  txn_id, nameDest, step,
  dest_prior_txn_count, dest_prior_amount_sum, dest_prior_amount_mean,
  dest_prior_amount_max, dest_prior_amount_min, dest_prior_step_last,
  dest_steps_since_last, new_destination_indicator, dest_is_merchant,
  dest_amount_vs_prior_mean
FROM features;
"""


def find_repo_root(start: Path) -> Path:
    start = start.resolve()
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists() or (candidate / "COLLABORATION_GUIDE.md").exists():
            return candidate
    return start


def sql_str(path: Path | str) -> str:
    return str(path).replace("'", "''")


def scalar(con: duckdb.DuckDBPyConnection, sql: str) -> object:
    return con.execute(sql).fetchone()[0]


def validate_raw_csv_header(raw_csv: Path) -> None:
    with raw_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        header_line = handle.readline().rstrip("\r\n")
    header = header_line.split(",")
    assert header == EXPECTED_RAW_COLUMNS, f"unexpected raw header: {header}"


def validate_staged(con: duckdb.DuckDBPyConnection) -> None:
    n = scalar(con, "SELECT COUNT(*) FROM staged")
    assert isinstance(n, int) and n > 0, "raw dataset is empty"
    present = {c[0] for c in con.execute("DESCRIBE staged").fetchall()}
    missing = [c for c in EXPECTED_RAW_COLUMNS if c not in present]
    assert not missing, f"missing raw columns: {missing}"
    null_filter = " OR ".join(f"{c} IS NULL" for c in EXPECTED_RAW_COLUMNS)
    assert scalar(con, f"SELECT COUNT(*) FROM staged WHERE {null_filter}") == 0, "nulls in required raw columns"
    assert scalar(con, "SELECT COUNT(*) FROM staged WHERE trim(nameOrig) = '' OR trim(nameDest) = ''") == 0, "empty account names"
    allowed = ", ".join(f"'{t}'" for t in ALLOWED_TYPES)
    assert scalar(con, f"SELECT COUNT(*) FROM staged WHERE type NOT IN ({allowed})") == 0, "unknown transaction type"
    assert scalar(con, "SELECT COUNT(*) FROM staged WHERE step < 1") == 0, "invalid step"
    assert scalar(con, "SELECT COUNT(*) FROM staged WHERE amount < 0") == 0, "negative amount"
    assert scalar(con, "SELECT COUNT(*) FROM staged WHERE oldbalanceOrg < 0 OR newbalanceOrig < 0 OR oldbalanceDest < 0 OR newbalanceDest < 0") == 0, "negative balance"
    assert scalar(con, "SELECT COUNT(*) FROM staged WHERE isFraud NOT IN (0, 1) OR isFlaggedFraud NOT IN (0, 1)") == 0, "label not in {0,1}"
    assert scalar(con, "SELECT COUNT(*) FROM staged WHERE isFlaggedFraud = 1 AND isFraud = 0") == 0, "isFlaggedFraud=1 requires isFraud=1"
    assert scalar(con, "SELECT COUNT(*) FROM staged WHERE isFraud = 1 AND type NOT IN ('TRANSFER', 'CASH_OUT')") == 0, "isFraud=1 outside TRANSFER/CASH_OUT"


def build_report(findings: dict) -> str:
    bl = findings["balance_and_leakage"]
    isf = findings["isflaggedfraud"]
    p = findings["partitions"]
    lines: list[str] = []
    lines.append("# Label leakage and simulator artifact analysis")
    lines.append("")
    lines.append("Generated by `scripts/prepare_data.py`. All numbers measured on the full dataset.")
    lines.append("")
    lines.append("## Dataset")
    lines.append("")
    lines.append(f"- total rows: {findings['total_rows']}")
    lines.append(f"- fraud rows (isFraud=1): {findings['fraud_count']}")
    lines.append(f"- fraud rate: {findings['fraud_rate']}")
    lines.append(f"- steps: {findings['steps_total']} ({findings['step_min']}..{findings['step_max']})")
    lines.append(f"- distinct origin accounts: {findings['n_orig_accounts']}")
    lines.append(f"- distinct destination accounts: {findings['n_dest_accounts']} (merchant `M%` destinations: {findings['n_merchant_dest']})")
    lines.append("")
    lines.append("## Fraud by transaction type")
    lines.append("")
    lines.append("| type | total | fraud | fraud_rate |")
    lines.append("|---|---|---|---|")
    for r in findings["fraud_by_type"]:
        lines.append(f"| {r['type']} | {r['total']} | {r['fraud']} | {r['fraud_rate']} |")
    lines.append("")
    lines.append(f"- fraud occurs only in: {findings['fraud_only_types']}")
    lines.append("- the synthetic `step` field is simulated time, not a real calendar timestamp.")
    lines.append("")
    lines.append("## isFlaggedFraud artifact")
    lines.append("")
    lines.append(f"- flagged total: {isf['flagged_total']}")
    lines.append(f"- flagged and isFraud=1: {isf['flagged_and_fraud']}")
    lines.append(f"- flagged but isFraud=0: {isf['flagged_not_fraud']}")
    lines.append(f"- flagged min amount: {isf['flagged_min_amount']}")
    lines.append(f"- flagged max amount: {isf['flagged_max_amount']}")
    lines.append(f"- flagged types: {findings['isflaggedfraud_types']}")
    lines.append("- `isFlaggedFraud` is a separate annotation, not the same as `isFraud`; it is a label and is excluded from agent-visible views.")
    lines.append("")
    lines.append("## Chronological partitions (whole-step boundaries)")
    lines.append("")
    lines.append(f"- n_steps={p['n_steps']}, train_end_step={p['train_end_step']}, validation_end_step={p['validation_end_step']}")
    lines.append("")
    lines.append("| split | rows | fraud | fraud_rate | step_min | step_max |")
    lines.append("|---|---|---|---|---|---|")
    for r in findings["split_stats"]:
        lines.append(f"| {r['split']} | {r['rows']} | {r['fraud']} | {r['fraud_rate']} | {r['step_min']} | {r['step_max']} |")
    lines.append("")
    lines.append("- all transactions sharing a `step` are kept in one partition; splits are chronological.")
    lines.append("- fraud prevalence varies across time, so random splitting is not used.")
    lines.append("")
    lines.append("## Balance mismatch and leakage-prone fields")
    lines.append("")
    lines.append(f"- orig_balance_mismatch rate overall={bl['orig_mismatch_rate']}, fraud={bl['orig_mismatch_rate_fraud']}, nonfraud={bl['orig_mismatch_rate_nonfraud']}")
    lines.append(f"- dest_balance_mismatch rate overall={bl['dest_mismatch_rate']}, fraud={bl['dest_mismatch_rate_fraud']}, nonfraud={bl['dest_mismatch_rate_nonfraud']}")
    lines.append(f"- orig_balance_drained rate fraud={bl['orig_drained_rate_fraud']}, nonfraud={bl['orig_drained_rate_nonfraud']}")
    lines.append(f"- orig_balance_zero_before rate fraud={bl['orig_zero_before_rate_fraud']}, nonfraud={bl['orig_zero_before_rate_nonfraud']}")
    lines.append("")
    lines.append("### Balance mismatch grouped by transaction type")
    lines.append("")
    lines.append("| type | total | orig_mismatch_count | orig_mismatch_rate | dest_mismatch_count | dest_mismatch_rate |")
    lines.append("|---|---|---|---|---|---|")
    for r in findings["balance_mismatch_by_type"]:
        lines.append(f"| {r['type']} | {r['total']} | {r['orig_mismatch_count']} | {r['orig_mismatch_rate']} | {r['dest_mismatch_count']} | {r['dest_mismatch_rate']} |")
    lines.append("")
    lines.append("- a balance mismatch is not automatically evidence of fraud.")
    lines.append("- post-transaction fields `newbalanceOrig` / `newbalanceDest` and anything derived from them (`orig_balance_mismatch`, `dest_balance_mismatch`, `orig_balance_drained`, `dest_balance_zero_after`) are leakage-prone for scoring at transaction time and are excluded from agent-visible views.")
    lines.append("- ground-truth labels `isFraud` / `isFlaggedFraud` are never exposed to agent-visible views; they are stored only in the separate protected label dataset; `analytics.duckdb` contains no label columns.")
    lines.append("")
    lines.append("## Historical aggregates")
    lines.append("")
    lines.append("- account-history and destination-profile features use only information from strictly earlier `step`s (`RANGE BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING`); same-step and future rows are excluded.")
    lines.append("- PaySim has no intra-step timestamp; within-step ordering is not used for historical features, and all transactions in a step share the same history cutoff.")
    lines.append("- `orig_*` / `dest_*` prior aggregates use data available before the transaction's step; first-seen accounts/destinations yield count 0 and null means.")
    return "\n".join(lines) + "\n"


def run(raw_csv: Path, out_data: Path, docs_dir: Path) -> dict:
    validate_raw_csv_header(raw_csv)

    processed_dir = out_data / "processed"
    protected_dir = out_data / "protected"
    analytics_db = out_data / "analytics.duckdb"
    processed_dir.mkdir(parents=True, exist_ok=True)
    protected_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    parquet_raw = processed_dir / "transactions_raw.parquet"
    parquet_transactions = processed_dir / "transactions.parquet"
    protected_labels = protected_dir / "labels.parquet"
    protected_training = protected_dir / "training.parquet"

    for artifact in (
        analytics_db,
        analytics_db.with_name(analytics_db.name + ".wal"),
        parquet_raw,
        parquet_transactions,
        protected_labels,
        protected_training,
    ):
        if artifact.exists():
            artifact.unlink()

    read_csv = (
        f"read_csv('{sql_str(raw_csv)}', header=true, columns={CSV_COLUMNS}, "
        "parallel=false, sample_size=-1, auto_detect=false)"
    )

    con = duckdb.connect(str(analytics_db))
    try:
        con.execute(
            "CREATE OR REPLACE TEMP TABLE staged AS "
            f"SELECT ROW_NUMBER() OVER () - 1 AS txn_id, * FROM {read_csv}"
        )
        validate_staged(con)
        con.execute(f"COPY staged TO '{sql_str(parquet_raw)}' (FORMAT parquet, COMPRESSION zstd)")
        con.execute(
            "COPY (SELECT txn_id, isFraud, isFlaggedFraud FROM staged ORDER BY txn_id) "
            f"TO '{sql_str(protected_labels)}' (FORMAT parquet, COMPRESSION zstd)"
        )
        con.execute(
            "CREATE OR REPLACE TABLE transactions AS SELECT "
            "txn_id, step, type, amount, nameOrig, oldbalanceOrg, newbalanceOrig, "
            "nameDest, oldbalanceDest, newbalanceDest FROM staged"
        )
        con.execute(f"COPY transactions TO '{sql_str(parquet_transactions)}' (FORMAT parquet, COMPRESSION zstd)")
        con.execute(FEATURES_SQL)

        steps = [row[0] for row in con.execute("SELECT DISTINCT step FROM transactions ORDER BY step").fetchall()]
        n_steps = len(steps)
        train_cut = max(1, min(int(n_steps * TRAIN_FRACTION), n_steps - 2))
        validation_cut = max(train_cut + 1, min(int(n_steps * (TRAIN_FRACTION + VALIDATION_FRACTION)), n_steps - 1))
        train_end_step = steps[train_cut - 1]
        validation_end_step = steps[min(validation_cut, n_steps) - 1]
        con.execute(
            "CREATE OR REPLACE TABLE partitions AS "
            "SELECT txn_id, step, "
            f"CASE WHEN step <= {train_end_step} THEN 'train' "
            f"WHEN step <= {validation_end_step} THEN 'validation' "
            "ELSE 'test' END AS split FROM transactions"
        )
        con.execute(VIEWS_SQL)

        labels_src = f"read_parquet('{sql_str(protected_labels)}')"
        con.execute(
            "COPY (SELECT f.*, l.isFraud, l.isFlaggedFraud, p.split "
            "FROM features f "
            f"JOIN {labels_src} l USING (txn_id) "
            "JOIN partitions p USING (txn_id) "
            f"ORDER BY f.txn_id) TO '{sql_str(protected_training)}' (FORMAT parquet, COMPRESSION zstd)"
        )

        findings = collect_findings(con, labels_src, n_steps, train_end_step, validation_end_step)
        report_text = build_report(findings)
        (docs_dir / "label_leakage_and_simulator_artifacts.md").write_text(report_text)
        findings["report"] = report_text

        con.execute("DROP TABLE IF EXISTS staged")
        assert_agent_visible_safe(con, label_columns=LABEL_COLUMNS)

        findings["artifacts"] = {
            "analytics_db": str(analytics_db),
            "parquet_raw": str(parquet_raw),
            "parquet_transactions": str(parquet_transactions),
            "protected_labels": str(protected_labels),
            "protected_training": str(protected_training),
            "report": str(docs_dir / "label_leakage_and_simulator_artifacts.md"),
        }
        return findings
    finally:
        con.execute("DROP TABLE IF EXISTS staged")
        con.close()


def collect_findings(con: duckdb.DuckDBPyConnection, labels_src: str, n_steps: int, train_end_step: int, validation_end_step: int) -> dict:
    findings: dict = {}
    findings["total_rows"] = scalar(con, "SELECT COUNT(*) FROM transactions")
    findings["fraud_count"] = scalar(con, f"SELECT COUNT(*) FROM {labels_src} WHERE isFraud = 1")
    findings["fraud_rate"] = scalar(con, f"SELECT ROUND(AVG(isFraud), 6) FROM {labels_src}")
    findings["steps_total"] = scalar(con, "SELECT COUNT(DISTINCT step) FROM transactions")
    findings["step_min"] = scalar(con, "SELECT MIN(step) FROM transactions")
    findings["step_max"] = scalar(con, "SELECT MAX(step) FROM transactions")
    findings["n_orig_accounts"] = scalar(con, "SELECT COUNT(DISTINCT nameOrig) FROM transactions")
    findings["n_dest_accounts"] = scalar(con, "SELECT COUNT(DISTINCT nameDest) FROM transactions")
    findings["n_merchant_dest"] = scalar(con, "SELECT COUNT(DISTINCT nameDest) FROM transactions WHERE nameDest LIKE 'M%'")

    findings["fraud_by_type"] = con.execute(
        "SELECT t.type, COUNT(*) AS total, COALESCE(SUM(l.isFraud), 0) AS fraud, "
        "ROUND(AVG(l.isFraud), 6) AS fraud_rate "
        f"FROM transactions t JOIN {labels_src} l USING (txn_id) GROUP BY t.type ORDER BY t.type"
    ).fetchdf().to_dict("records")
    findings["fraud_only_types"] = [r["type"] for r in findings["fraud_by_type"] if r["fraud"] > 0]

    findings["isflaggedfraud"] = con.execute(
        "SELECT "
        "COUNT(*) FILTER (WHERE l.isFlaggedFraud = 1) AS flagged_total, "
        "COUNT(*) FILTER (WHERE l.isFlaggedFraud = 1 AND l.isFraud = 1) AS flagged_and_fraud, "
        "COUNT(*) FILTER (WHERE l.isFlaggedFraud = 1 AND l.isFraud = 0) AS flagged_not_fraud, "
        "MIN(t.amount) FILTER (WHERE l.isFlaggedFraud = 1) AS flagged_min_amount, "
        "MAX(t.amount) FILTER (WHERE l.isFlaggedFraud = 1) AS flagged_max_amount "
        f"FROM {labels_src} l JOIN transactions t USING (txn_id)"
    ).fetchdf().to_dict("records")[0]
    findings["isflaggedfraud_types"] = [
        r[0] for r in con.execute(
            f"SELECT DISTINCT t.type FROM {labels_src} l JOIN transactions t USING (txn_id) "
            "WHERE l.isFlaggedFraud = 1 ORDER BY t.type"
        ).fetchall()
    ]

    findings["split_stats"] = con.execute(
        "SELECT p.split, COUNT(*) AS rows, COALESCE(SUM(l.isFraud), 0) AS fraud, "
        "ROUND(AVG(l.isFraud), 6) AS fraud_rate, MIN(p.step) AS step_min, MAX(p.step) AS step_max "
        f"FROM partitions p JOIN {labels_src} l USING (txn_id) "
        "GROUP BY p.split ORDER BY MIN(p.step)"
    ).fetchdf().to_dict("records")
    findings["partitions"] = {
        "n_steps": n_steps,
        "train_end_step": train_end_step,
        "validation_end_step": validation_end_step,
        "train_fraction": TRAIN_FRACTION,
        "validation_fraction": VALIDATION_FRACTION,
    }

    findings["balance_and_leakage"] = con.execute(
        "SELECT "
        "ROUND(AVG(f.orig_balance_mismatch::INT), 6) AS orig_mismatch_rate, "
        "ROUND(AVG(f.orig_balance_mismatch::INT) FILTER (WHERE l.isFraud = 1), 6) AS orig_mismatch_rate_fraud, "
        "ROUND(AVG(f.orig_balance_mismatch::INT) FILTER (WHERE l.isFraud = 0), 6) AS orig_mismatch_rate_nonfraud, "
        "ROUND(AVG(f.dest_balance_mismatch::INT), 6) AS dest_mismatch_rate, "
        "ROUND(AVG(f.dest_balance_mismatch::INT) FILTER (WHERE l.isFraud = 1), 6) AS dest_mismatch_rate_fraud, "
        "ROUND(AVG(f.dest_balance_mismatch::INT) FILTER (WHERE l.isFraud = 0), 6) AS dest_mismatch_rate_nonfraud, "
        "ROUND(AVG(f.orig_balance_drained::INT) FILTER (WHERE l.isFraud = 1), 6) AS orig_drained_rate_fraud, "
        "ROUND(AVG(f.orig_balance_drained::INT) FILTER (WHERE l.isFraud = 0), 6) AS orig_drained_rate_nonfraud, "
        "ROUND(AVG(f.orig_balance_zero_before::INT) FILTER (WHERE l.isFraud = 1), 6) AS orig_zero_before_rate_fraud, "
        "ROUND(AVG(f.orig_balance_zero_before::INT) FILTER (WHERE l.isFraud = 0), 6) AS orig_zero_before_rate_nonfraud "
        f"FROM features f JOIN {labels_src} l USING (txn_id)"
    ).fetchdf().to_dict("records")[0]

    findings["balance_mismatch_by_type"] = con.execute(
        "SELECT f.type, COUNT(*) AS total, "
        "COUNT(*) FILTER (WHERE f.orig_balance_mismatch) AS orig_mismatch_count, "
        "ROUND(AVG(f.orig_balance_mismatch::INT), 6) AS orig_mismatch_rate, "
        "COUNT(*) FILTER (WHERE f.dest_balance_mismatch) AS dest_mismatch_count, "
        "ROUND(AVG(f.dest_balance_mismatch::INT), 6) AS dest_mismatch_rate "
        "FROM features f GROUP BY f.type ORDER BY f.type"
    ).fetchdf().to_dict("records")

    findings["leakage_prone_fields"] = [
        "isFraud", "isFlaggedFraud", "newbalanceOrig", "newbalanceDest",
        "orig_balance_mismatch", "dest_balance_mismatch", "orig_balance_drained", "dest_balance_zero_after",
    ]
    return findings


def assert_agent_visible_safe(con: duckdb.DuckDBPyConnection, label_columns: tuple[str, ...]) -> None:
    lowered = {c.lower() for c in label_columns}
    schema_objects = con.execute(
        "SELECT 'table' AS kind, table_name AS name, schema_name FROM duckdb_tables() WHERE schema_name = 'main' "
        "UNION ALL SELECT 'view', view_name, schema_name FROM duckdb_views() WHERE schema_name = 'main'"
    ).fetchall()
    for kind, name, schema_name in schema_objects:
        cols = {c[0].lower() for c in con.execute(f'DESCRIBE "{name}"').fetchall()}
        leaked = lowered & cols
        assert not leaked, f"label columns {sorted(leaked)} exposed in {kind} {schema_name}.{name}"
    main_tables = {r[0] for r in con.execute("SELECT table_name FROM duckdb_tables() WHERE schema_name = 'main'").fetchall()}
    assert "transactions_raw" not in main_tables
    main_views = {r[0] for r in con.execute("SELECT view_name FROM duckdb_views() WHERE schema_name = 'main'").fetchall()}
    assert "labels" not in main_views
    agent_views = sorted(v for v in main_views if v.startswith("v_"))
    assert agent_views == ["v_account_history", "v_destination_profile", "v_transactions"], agent_views
    for view in agent_views:
        cols = {c[0].lower() for c in con.execute(f'DESCRIBE "{view}"').fetchall()}
        assert not any(c.startswith("newbalance") for c in cols), view


def main() -> None:
    repo_root = find_repo_root(Path.cwd())
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, default=repo_root / "data" / "raw" / RAW_CSV_NAME)
    parser.add_argument("--out", type=Path, default=repo_root / "data")
    parser.add_argument("--docs", type=Path, default=repo_root / "docs")
    args = parser.parse_args()
    findings = run(args.raw, args.out, args.docs)
    printable = {k: v for k, v in findings.items() if k != "report"}
    print(json.dumps(printable, indent=2, default=str))


if __name__ == "__main__":
    main()
