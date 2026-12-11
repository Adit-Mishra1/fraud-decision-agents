from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.prepare_data import EXPECTED_RAW_COLUMNS, LABEL_COLUMNS, run

HEADER = ",".join(EXPECTED_RAW_COLUMNS)

RAW_ROWS = []
for step in range(1, 11):
    RAW_ROWS.append(f"{step},PAYMENT,100.0,C{step},1000.0,900.0,M{step},0.0,100.0,0,0")
    RAW_ROWS.append(f"{step},TRANSFER,50.0,C{step},1000.0,950.0,Cx{step},0.0,50.0,0,0")
for step in (3, 7, 10):
    RAW_ROWS.append(f"{step},TRANSFER,900.0,C{step},950.0,0.0,Cx{step},0.0,950.0,1,0")


def write_csv(path: Path, rows: list[str], header: str = HEADER) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + "\n" + "\n".join(rows) + "\n")
    return path


def make_raw(tmp_path: Path, rows: list[str] | None = None, header: str = HEADER) -> Path:
    return write_csv(tmp_path / "raw.csv", RAW_ROWS if rows is None else rows, header)


def lower_labels() -> set[str]:
    return {c.lower() for c in LABEL_COLUMNS}


def test_reproducible_and_label_separation(tmp_path):
    raw = make_raw(tmp_path)
    out1 = tmp_path / "a"
    out2 = tmp_path / "b"
    run(raw, out1 / "data", out1 / "docs")
    run(raw, out2 / "data", out2 / "docs")
    db1 = duckdb.connect(str(out1 / "data" / "analytics.duckdb"), read_only=True)
    db2 = duckdb.connect(str(out2 / "data" / "analytics.duckdb"), read_only=True)
    n = db1.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    assert n == len(RAW_ROWS)
    assert db1.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == db2.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    assert db1.execute("SELECT txn_id, step, type, amount FROM transactions ORDER BY txn_id").fetchall() == db2.execute("SELECT txn_id, step, type, amount FROM transactions ORDER BY txn_id").fetchall()
    assert db1.execute("SELECT COUNT(DISTINCT txn_id) FROM transactions").fetchone()[0] == n
    assert db1.execute("SELECT MIN(txn_id) FROM transactions").fetchone()[0] == 0
    assert db1.execute("SELECT MAX(txn_id) FROM transactions").fetchone()[0] == n - 1
    tables = {r[0] for r in db1.execute("SELECT table_name FROM duckdb_tables() WHERE schema_name='main'").fetchall()}
    views = {r[0] for r in db1.execute("SELECT view_name FROM duckdb_views() WHERE schema_name='main'").fetchall()}
    assert tables == {"transactions", "features", "partitions"}
    assert {"v_transactions", "v_account_history", "v_destination_profile"}.issubset(views)
    assert "transactions_raw" not in tables
    assert "labels" not in views and "labels" not in tables
    for name in tables | views:
        cols = {c[0].lower() for c in db1.execute(f'DESCRIBE "{name}"').fetchall()}
        assert not (lower_labels() & cols), name
    for view in [v for v in views if v.startswith("v_")]:
        cols = {c[0].lower() for c in db1.execute(f'DESCRIBE "{view}"').fetchall()}
        assert not any(c.startswith("newbalance") for c in cols), view
    protected = duckdb.connect(":memory:")
    labels = protected.execute(f"SELECT * FROM read_parquet('{out1 / 'data' / 'protected' / 'labels.parquet'}')").fetchall()
    training = protected.execute(f"SELECT * FROM read_parquet('{out1 / 'data' / 'protected' / 'training.parquet'}')").fetchall()
    assert len(labels) == n
    assert len(training) == n
    assert sum(int(r[1]) for r in labels) == 3
    assert (out1 / "data" / "processed" / "transactions_raw.parquet").exists()
    assert (out1 / "data" / "processed" / "transactions.parquet").exists()
    assert (out1 / "docs" / "label_leakage_and_simulator_artifacts.md").exists()
    db1.close()
    db2.close()
    protected.close()


def test_chronological_whole_step_partitions(tmp_path):
    raw = make_raw(tmp_path)
    out = tmp_path / "o"
    run(raw, out / "data", out / "docs")
    con = duckdb.connect(str(out / "data" / "analytics.duckdb"), read_only=True)
    assert con.execute("SELECT COUNT(*) FROM (SELECT step FROM partitions GROUP BY step HAVING COUNT(DISTINCT split) > 1)").fetchone()[0] == 0
    splits = sorted(r[0] for r in con.execute("SELECT DISTINCT split FROM partitions").fetchall())
    assert splits == ["test", "train", "validation"]
    order = con.execute("SELECT MAX(step) FILTER (WHERE split='train'), MIN(step) FILTER (WHERE split='validation'), MAX(step) FILTER (WHERE split='validation'), MIN(step) FILTER (WHERE split='test') FROM partitions").fetchone()
    assert order[0] < order[1] and order[2] < order[3]
    con.close()


def test_no_future_leakage(tmp_path):
    raw = make_raw(tmp_path)
    out = tmp_path / "o"
    run(raw, out / "data", out / "docs")
    con = duckdb.connect(str(out / "data" / "analytics.duckdb"), read_only=True)
    assert con.execute("SELECT COUNT(*) FROM features WHERE orig_prior_step_last IS NOT NULL AND orig_prior_step_last >= step").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM features WHERE dest_prior_step_last IS NOT NULL AND dest_prior_step_last >= step").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM features WHERE (orig_prior_txn_count=0) <> (orig_prior_step_last IS NULL)").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM features WHERE new_destination_indicator <> (dest_prior_txn_count=0)").fetchone()[0] == 0
    con.close()


def test_raw_validation_rejects_bad_header(tmp_path):
    raw = make_raw(tmp_path, header="step,type,amount")
    with pytest.raises(AssertionError):
        run(raw, tmp_path / "data", tmp_path / "docs")


def test_bad_header_preserves_existing_artifact(tmp_path):
    raw = make_raw(tmp_path, header="step,type,amount")
    out_data = tmp_path / "data"
    out_data.mkdir()
    artifact = out_data / "analytics.duckdb"
    original_contents = b"pre-existing valid artifact contents"
    artifact.write_bytes(original_contents)

    with pytest.raises(AssertionError):
        run(raw, out_data, tmp_path / "docs")

    assert artifact.exists()
    assert artifact.read_bytes() == original_contents


def test_raw_validation_rejects_label_outside_allowed_type(tmp_path):
    rows = list(RAW_ROWS) + ["5,PAYMENT,100.0,Cx,1000.0,900.0,Mx,0.0,100.0,1,0"]
    raw = make_raw(tmp_path, rows=rows)
    with pytest.raises(AssertionError):
        run(raw, tmp_path / "data", tmp_path / "docs")


def test_raw_validation_rejects_flagged_without_fraud(tmp_path):
    rows = list(RAW_ROWS) + ["5,TRANSFER,100.0,Cx,1000.0,900.0,Cy,0.0,100.0,0,1"]
    raw = make_raw(tmp_path, rows=rows)
    with pytest.raises(AssertionError):
        run(raw, tmp_path / "data", tmp_path / "docs")


def test_raw_validation_rejects_null_and_negative(tmp_path):
    rows = list(RAW_ROWS) + ["5,TRANSFER,,Cx,1000.0,900.0,Cy,0.0,100.0,0,0"]
    raw = make_raw(tmp_path, rows=rows)
    with pytest.raises((AssertionError, duckdb.Error)):
        run(raw, tmp_path / "data", tmp_path / "docs")
    rows = list(RAW_ROWS) + ["5,TRANSFER,-1.0,Cx,1000.0,900.0,Cy,0.0,100.0,0,0"]
    raw = write_csv(tmp_path / "n2" / "raw.csv", rows)
    with pytest.raises(AssertionError):
        run(raw, tmp_path / "data2", tmp_path / "docs2")
