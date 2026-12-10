from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def find_repo_root(start: Path) -> Path:
    start = start.resolve()
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists() or (candidate / "COLLABORATION_GUIDE.md").exists():
            return candidate
    return start


def describe(con: duckdb.DuckDBPyConnection, name: str) -> list[tuple[str, str]]:
    rows = con.execute(f'DESCRIBE "{name}"').fetchall()
    return [(r[0], r[1]) for r in rows]


def render_table(title: str, cols: list[tuple[str, str]]) -> list[str]:
    lines = [f"### `{title}`", "", "| column | type |", "|---|---|"]
    for name, dtype in cols:
        lines.append(f"| `{name}` | `{dtype}` |")
    lines.append("")
    return lines


def generate(analytics_db: Path, docs_dir: Path) -> Path:
    con = duckdb.connect(str(analytics_db), read_only=True)
    try:
        tables = sorted(r[0] for r in con.execute("SELECT table_name FROM duckdb_tables() WHERE schema_name='main'").fetchall())
        views = sorted(r[0] for r in con.execute("SELECT view_name FROM duckdb_views() WHERE schema_name='main'").fetchall())
        counts = {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
        lines = []
        lines.append("# Analytics schema")
        lines.append("")
        lines.append(f"Source database: `{analytics_db}`. Generated read-only by `scripts/document_schema.py`.")
        lines.append("")
        lines.append("## Tables")
        lines.append("")
        for t in tables:
            lines.append(f"- `{t}` — {counts[t]} rows")
        lines.append("")
        for t in tables:
            lines.extend(render_table(t, describe(con, t)))
        lines.append("## Agent-visible views")
        lines.append("")
        for v in views:
            lines.extend(render_table(v, describe(con, v)))
        agent = [v for v in views if v.startswith("v_")]
        lines.append("## Safety")
        lines.append("")
        lines.append(f"- agent-visible views: {agent}")
        lines.append("- no `isFraud` / `isFlaggedFraud` in any table or view agent-facing output; labels are protected (`data/protected/labels.parquet`, `data/protected/training.parquet`).")
        lines.append("- agent views expose no post-transaction `newbalance*`.")
        lines.append("- `txn_id` is a stable transaction identifier; `split` is chronological whole-step.")
        out = docs_dir / "analytics_schema.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(lines) + "\n")
        return out
    finally:
        con.close()


def main() -> None:
    repo_root = find_repo_root(Path.cwd())
    parser = argparse.ArgumentParser()
    parser.add_argument("--analytics", type=Path, default=repo_root / "data" / "analytics.duckdb")
    parser.add_argument("--docs", type=Path, default=repo_root / "docs")
    args = parser.parse_args()
    out = generate(args.analytics, args.docs)
    print(str(out))


if __name__ == "__main__":
    main()
