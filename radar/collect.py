"""One collection run: every enabled source, isolated failures, normalize, dedupe, write data/."""

from __future__ import annotations

import asyncio
import gzip
import json
import logging
import os
import re
import sqlite3
import time
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import yaml

from radar.ai import classify_jobs
from radar.dedupe import dedupe, load_aliases
from radar.models import AiStats, Job, RawJob, RunReport, SourceResult
from radar.net import open_http
from radar.normalize import normalize
from radar.sources import ALL_SOURCES, RunContext
from radar.sources.inhire import enrich as inhire_enrich
from radar.stats import aggregate

log = logging.getLogger("radar")

ENV_KEYS = (
    "ADZUNA_APP_ID",
    "ADZUNA_APP_KEY",
    "JOOBLE_KEY",
    "GITHUB_TOKEN",
    "HIMALAYAS_API_KEY",
)
SOURCE_TIMEOUT_S = float(os.environ.get("RADAR_SOURCE_TIMEOUT", "900"))


def _redact(text: str) -> str:
    """Error text goes to the public data/ folder: drop any key that sits in it (Jooble puts it in the URL)."""
    for key in ENV_KEYS:
        value = os.environ.get(key)
        if value:
            text = text.replace(value, "***")
    return text


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "wt", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def iso_week(d: date) -> str:
    year, week, _ = d.isocalendar()
    return f"{year}-{week:02d}"


def blocklist_pattern(value: str | None) -> re.Pattern[str] | None:
    """Optional comma-separated terms (env RADAR_BLOCKLIST) to keep out of published data."""
    terms = [t.strip() for t in (value or "").split(",") if t.strip()]
    if not terms:
        return None
    return re.compile("|".join(re.escape(t) for t in terms), re.IGNORECASE)


def is_blocked(job: Job, pattern: re.Pattern[str] | None) -> bool:
    if pattern is None:
        return False
    haystack = " ".join([job.title, job.company, job.url, *job.urls.values()])
    return bool(pattern.search(haystack))


def carry_over(previous: dict[str, Any], failed: set[str], week: str) -> list[Job]:
    """Jobs a failed source brought earlier in the same ISO week, so a failure never erases them.

    Only the previous run of the same week counts: older jobs may have closed since then.
    """
    generated = str(previous.get("generated_at") or "")[:10]
    if not failed or not generated:
        return []
    try:
        if iso_week(date.fromisoformat(generated)) != week:
            return []
    except ValueError:
        return []
    out: list[Job] = []
    for row in previous.get("jobs") or []:
        if not failed & set(row.get("sources") or []):
            continue
        try:
            out.append(Job(**row))
        except Exception:  # an old, incompatible row is simply not carried
            continue
    return out


async def _run_source(name: str, ctx: RunContext, http: Any) -> tuple[SourceResult, list[RawJob]]:
    cls = ALL_SOURCES[name]
    source = cls(http, ctx)
    missing = source.missing_env()
    if missing:
        return SourceResult(
            source=name, ok=True, skipped_reason=f"missing env: {', '.join(missing)}"
        ), []
    started = time.monotonic()
    try:
        async with asyncio.timeout(SOURCE_TIMEOUT_S):
            raws = await source.fetch()
    except Exception as exc:  # one source failing must not stop the others
        log.warning("source %s failed: %s", name, _redact(repr(exc)))
        reason = _redact(f"{type(exc).__name__}: {exc}").strip()[:300]
        return SourceResult(
            source=name, ok=False, error=reason, seconds=round(time.monotonic() - started, 1)
        ), []
    return SourceResult(
        source=name, ok=True, raw=len(raws), seconds=round(time.monotonic() - started, 1)
    ), raws


def _archive(db_path: Path, run_at: str, jobs: list[Job]) -> None:
    """Local SQLite archive (git-ignored) with every run, for later analysis."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as con:
        con.execute(
            "create table if not exists job_snapshot ("
            " run_at text, id text, sources text, title text, company text, data text,"
            " primary key (run_at, id))"
        )
        con.executemany(
            "insert or replace into job_snapshot values (?, ?, ?, ?, ?, ?)",
            [
                (run_at, j.id, ",".join(j.sources), j.title, j.company, j.model_dump_json())
                for j in jobs
            ],
        )


async def collect(
    root: Path, only: list[str] | None = None, today: date | None = None
) -> RunReport:
    data_dir = root / "data"
    today = today or datetime.now(UTC).date()
    started_at = datetime.now(UTC).isoformat(timespec="seconds")

    src_cfg = (load_yaml(root / "config" / "sources.yaml").get("sources")) or {}
    companies = load_yaml(root / "config" / "companies.yaml")
    state: dict[str, Any] = load_json(data_dir / "state.json", {})
    previous = load_json(data_dir / "jobs-latest.json", {"jobs": []})
    first_seen: dict[str, date] = {}
    for j in previous.get("jobs") or []:
        try:
            first_seen[str(j["id"])] = date.fromisoformat(str(j["first_seen"]))
        except (KeyError, ValueError):
            continue

    ctx = RunContext(
        today=today,
        state=state,
        config={"companies": companies},
        env={k: os.environ[k] for k in ENV_KEYS if os.environ.get(k)},
    )

    results: list[SourceResult] = []
    names: list[str] = []
    for name in ALL_SOURCES:
        cfg = src_cfg.get(name) or {}
        if only and name not in only:
            continue
        if not cfg.get("enabled", False):
            results.append(
                SourceResult(
                    source=name,
                    ok=True,
                    skipped_reason=f"disabled: {cfg.get('reason', 'not enabled in config')}",
                )
            )
            continue
        names.append(name)

    raws_by_source: dict[str, list[RawJob]] = {}
    async with open_http() as http:
        outcomes = await asyncio.gather(*(_run_source(n, ctx, http) for n in names))
        for result, raws in outcomes:
            results.append(result)
            raws_by_source[result.source] = raws
        all_raws = [r for n in names for r in raws_by_source.get(n, [])]
        try:
            all_raws = await inhire_enrich(http, all_raws)
        except Exception as exc:
            log.warning("inhire enrichment failed: %r", exc)
    # Raw postings, texts included, for ``radar eval``. Kept out of git (.cache/ is ignored):
    # full posting texts never go to the published data.
    raw_dump = Path(os.environ.get("RADAR_DUMP_RAW") or root / ".cache" / "raw-latest.jsonl.gz")
    write_jsonl(raw_dump, [r.model_dump(mode="json") for r in all_raws])

    tenants = set(state.get("inhire_tenants") or [])
    for raw in all_raws:
        m = re.search(r"https?://([a-z0-9-]+)\.inhire\.app/", raw.url + " " + raw.description)
        if m and m.group(1) not in {"files", "api", "www"}:
            tenants.add(m.group(1))
    state["inhire_tenants"] = sorted(tenants)

    blocked = blocklist_pattern(os.environ.get("RADAR_BLOCKLIST"))
    jobs: list[Job] = []
    raw_by_url: dict[str, RawJob] = {}
    kept: Counter[str] = Counter()
    for raw in all_raws:
        try:
            job = normalize(raw, today)
        except Exception as exc:
            log.warning("normalize failed for %s %s: %r", raw.source, raw.source_id, exc)
            continue
        if job is None or is_blocked(job, blocked):
            continue
        if job.id in first_seen:
            job.first_seen = min(job.first_seen, first_seen[job.id])
        jobs.append(job)
        raw_by_url[raw.url] = raw
        kept[raw.source] += 1
    failed = {r.source for r in results if not r.ok}
    seen_ids = {j.id for j in jobs}
    carried = [j for j in carry_over(previous, failed, iso_week(today)) if j.id not in seen_ids]
    jobs.extend(carried)
    carried_by: Counter[str] = Counter(s for j in carried for s in j.sources if s in failed)
    for res in results:
        res.kept = kept.get(res.source, 0)
        res.carried = carried_by.get(res.source, 0)

    unique = dedupe(jobs, load_aliases(root / "config" / "company_aliases.yaml"))
    dump_path = os.environ.get("RADAR_DUMP_PREDEDUPE")
    if dump_path:  # debugging aid: normalized jobs before dedupe
        write_json(Path(dump_path), [j.model_dump(mode="json") for j in jobs])
    for job in unique:
        if job.id in first_seen:
            job.first_seen = min(job.first_seen, first_seen[job.id])

    def raw_for(job: Job) -> RawJob | None:
        """The posting text with the most to read among the merged sources."""
        raws = [raw_by_url[u] for u in job.urls.values() if u in raw_by_url]
        return max(raws, key=lambda r: len(r.description), default=None)

    try:
        ai_stats = await classify_jobs(unique, raw_for, data_dir / "ai-cache.json")
    except Exception as exc:  # the AI is an extra: never lose a run because of it
        log.warning("AI classification failed: %r", exc)
        ai_stats = AiStats(status="unavailable", note=_redact(f"{type(exc).__name__}: {exc}")[:300])

    finished_at = datetime.now(UTC).isoformat(timespec="seconds")
    order = {n: i for i, n in enumerate(ALL_SOURCES)}
    results.sort(key=lambda r: order.get(r.source, 99))
    report = RunReport(
        started_at=started_at,
        finished_at=finished_at,
        sources=results,
        total_before_dedupe=len(jobs),
        total_after_dedupe=len(unique),
        ai=ai_stats,
    )

    write_json(
        data_dir / "jobs-latest.json",
        {
            "generated_at": finished_at,
            "count": len(unique),
            "jobs": [j.model_dump(mode="json") for j in unique],
        },
    )
    write_json(data_dir / "last-run.json", report.model_dump(mode="json"))
    week = iso_week(today)
    write_json(data_dir / "history" / f"{week}.json", aggregate(unique, week, today))
    try:
        from radar.analysis.publish import publish

        publish(data_dir, today)
    except Exception as exc:  # derived files: never lose the collected data because of them
        log.warning("analysis files failed: %r", exc)
    state.pop("ats_failures", None)
    write_json(data_dir / "state.json", state)
    try:
        _archive(data_dir / "radar.db", finished_at, unique)
    except sqlite3.Error as exc:
        log.warning("sqlite archive failed: %r", exc)
    return report


def format_report(report: RunReport) -> str:
    lines = [
        f"Run {report.started_at} -> {report.finished_at}",
        f"{'source':<14}{'status':<9}{'raw':>6}{'kept':>6}{'secs':>8}  note",
    ]
    for r in report.sources:
        if r.skipped_reason:
            status, note = "skipped", r.skipped_reason
        elif r.ok:
            status, note = "ok", ""
        else:
            status, note = "FAILED", r.error or ""
            if r.carried:
                note += f" (kept {r.carried} jobs from this week's earlier run)"
        lines.append(f"{r.source:<14}{status:<9}{r.raw:>6}{r.kept:>6}{r.seconds:>8.1f}  {note}")
    lines.append(f"total before dedupe: {report.total_before_dedupe}")
    lines.append(f"total after dedupe:  {report.total_after_dedupe}")
    ai = report.ai
    who = f"{ai.provider}:{ai.model}" if ai.provider else "none"
    lines.append(
        f"AI classification: {ai.status} (provider {who}; {ai.classified} classified, "
        f"{ai.cached} from cache, {ai.failed} left to rules, {ai.calls} calls)"
    )
    if ai.note:
        lines.append(f"AI note: {ai.note}")
    return "\n".join(lines)
