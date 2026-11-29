"""Open data: CSV and Parquet of the public cut (model fields + url, never the text) and of
the weekly counts, in ``data/export/``. See docs/dados-abertos.md for the license."""

from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from radar.models import Job

JOB_COLUMNS = [
    "id", "title", "company", "url", "sources", "posted_at", "first_seen", "city", "state",
    "country", "workplace", "contract", "level", "area", "techs", "english", "origin",
    "salary_min", "salary_max", "salary_currency", "salary_period", "classified_by",
]  # fmt: skip
WEEKLY_DIMENSIONS = (
    "by_tech", "by_area", "by_level", "by_workplace", "by_contract", "by_origin",
    "by_english", "by_salary_band", "by_currency", "by_source",
)  # fmt: skip


def job_rows(jobs: list[Job]) -> list[dict[str, Any]]:
    out = []
    for j in jobs:
        d = j.model_dump(mode="json")
        out.append({c: d.get(c) for c in JOB_COLUMNS})
    return out


def weekly_rows(weeks: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Long format: one row per (week, dimension, value)."""
    rows: list[dict[str, Any]] = []
    for week, data in sorted(weeks.items()):
        rows.append({"week": week, "dimension": "total", "value": "all",
                     "count": int(data.get("total") or 0)})  # fmt: skip
        for dim in WEEKLY_DIMENSIONS:
            for value, n in (data.get(dim) or {}).items():
                rows.append(
                    {"week": week, "dimension": dim[3:], "value": str(value), "count": int(n)}
                )
    return rows


def _csv(path: Path, rows: list[dict[str, Any]], columns: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=columns)
        w.writeheader()
        for r in rows:
            w.writerow({k: "; ".join(v) if isinstance(v, list) else v for k, v in r.items()})


def write_export(
    out_dir: Path, jobs: list[Job], weeks: dict[str, dict[str, Any]], today: date
) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    jr, wr = job_rows(jobs), weekly_rows(weeks)
    wcols = ["week", "dimension", "value", "count"]
    _csv(out_dir / "jobs.csv", jr, JOB_COLUMNS)
    _csv(out_dir / "weekly.csv", wr, wcols)

    def kind(c: str) -> Any:
        if c in ("sources", "techs"):
            return pa.list_(pa.string())
        return pa.float64() if c.startswith("salary_m") else pa.string()

    job_schema = pa.schema([pa.field(c, kind(c)) for c in JOB_COLUMNS])
    pq.write_table(pa.Table.from_pylist(jr, schema=job_schema), out_dir / "jobs.parquet")
    week_schema = pa.schema(
        [pa.field(c, pa.int64() if c == "count" else pa.string()) for c in wcols]
    )
    pq.write_table(pa.Table.from_pylist(wr, schema=week_schema), out_dir / "weekly.parquet")
    what = {
        "jobs.csv": "vagas da última coleta (campos do modelo + link, sem texto)",
        "jobs.parquet": "as mesmas vagas, em Parquet",
        "weekly.csv": "contagens por semana (tecnologia, área, nível, modelo, contrato, ...)",
        "weekly.parquet": "as mesmas contagens, em Parquet",
    }
    rows = {"jobs.csv": len(jr), "jobs.parquet": len(jr), "weekly.csv": len(wr),
            "weekly.parquet": len(wr)}  # fmt: skip
    manifest = {
        "generated": today.isoformat(),
        "license": "docs/dados-abertos.md",
        "files": [
            {"name": n, "what": what[n], "rows": rows[n], "bytes": (out_dir / n).stat().st_size}
            for n in what
        ],
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", "utf-8"
    )
    return [out_dir / n for n in (*what, "manifest.json")]
