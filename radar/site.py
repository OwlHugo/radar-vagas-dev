"""Build the static page: copy the template and the published data into site/."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from radar.sources import ALL_SOURCES

TEMPLATE = Path(__file__).parent / "site_template"
LABELS = {
    "vagas123": "123Vagas",
    "github": "GitHub (vagas BR)",
    "hackernews": "Hacker News",
    "remoteok": "Remote OK",
    "programathor": "ProgramaThor",
}
PUBLISHED = (
    "jobs-latest.json",
    "last-run.json",
    "eval.json",
    "trends.json",
    "currency.json",
    "companies.json",
)


def sources_meta(last_run: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    active = {
        s["source"]
        for s in (last_run or {}).get("sources", [])
        if s.get("ok") and not s.get("skipped_reason")
    }
    return {
        name: {
            "label": LABELS.get(name, name.capitalize()),
            "homepage": cls.homepage,
            "attribution": cls.attribution,
            "active": name in active,
        }
        for name, cls in ALL_SOURCES.items()
    }


def build_site(root: Path) -> Path:
    data_dir = root / "data"
    out = root / "site"
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(TEMPLATE, out)
    # cache-busting: a new build always loads the new JS/CSS
    index = out / "index.html"
    html = index.read_text("utf-8")
    for asset in ("logic.js", "app.js", "insights.js", "stack.js", "style.css"):
        digest = hashlib.sha1((out / asset).read_bytes()).hexdigest()[:8]
        html = html.replace(f'"{asset}"', f'"{asset}?v={digest}"')
    index.write_text(html, "utf-8")
    (out / "data").mkdir(exist_ok=True)
    for name in PUBLISHED:
        src = data_dir / name
        if src.exists():
            shutil.copy2(src, out / "data" / name)
    export = data_dir / "export"
    if export.is_dir():
        shutil.copytree(export, out / "data" / "export")
    from radar.alerts import write_feeds
    from radar.analysis.publish import load_jobs

    write_feeds(root, load_jobs(data_dir), out / "feeds")
    last_run_path = data_dir / "last-run.json"
    last_run = json.loads(last_run_path.read_text("utf-8")) if last_run_path.exists() else None
    (out / "data" / "sources.json").write_text(
        json.dumps(sources_meta(last_run), ensure_ascii=False, indent=1) + "\n", "utf-8"
    )
    return out
