"""The runner: failures are isolated, skipped sources are reported, data/ is written."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import ClassVar

import pytest

from radar.collect import blocklist_pattern, collect, format_report, iso_week
from radar.models import RawJob
from radar.site import build_site
from radar.sources.base import Source

TODAY = date(2026, 11, 29)


class GoodSource(Source):
    name: ClassVar[str] = "good"

    async def fetch(self) -> list[RawJob]:
        common = {"brazil_eligible": True, "workplace_hint": "remote"}
        return [
            RawJob(
                source="good",
                source_id="1",
                url="https://a.test/1",
                title="Desenvolvedor Python Sênior",
                company="Acme",
                description="Python, Django e PostgreSQL. Contratação PJ.",
                **common,
            ),
            RawJob(
                source="good",
                source_id="2",
                url="https://a.test/2",
                title="Desenvolvedor Python Sênior",
                company="ACME LTDA",
                **common,
            ),
            RawJob(
                source="good",
                source_id="3",
                url="https://a.test/3",
                title="Gerente de Vendas",
                company="Acme",
                **common,
            ),
        ]


class BrokenSource(Source):
    name: ClassVar[str] = "broken"

    async def fetch(self) -> list[RawJob]:
        raise RuntimeError("site is down")


class KeyedSource(Source):
    name: ClassVar[str] = "keyed"
    required_env: ClassVar[tuple[str, ...]] = ("SOME_KEY",)

    async def fetch(self) -> list[RawJob]:  # pragma: no cover - never called without key
        raise AssertionError


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    fake = {"good": GoodSource, "broken": BrokenSource, "keyed": KeyedSource, "paused": GoodSource}
    monkeypatch.setattr("radar.collect.ALL_SOURCES", fake)
    monkeypatch.setattr("radar.site.ALL_SOURCES", fake)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "sources.yaml").write_text(
        "sources:\n"
        "  good: {enabled: true}\n"
        "  broken: {enabled: true}\n"
        "  keyed: {enabled: true}\n"
        "  paused: {enabled: false, reason: 'terms forbid it'}\n"
    )
    return tmp_path


async def test_run_isolates_failures_and_writes_data(root: Path) -> None:
    report = await collect(root, today=TODAY)
    by = {r.source: r for r in report.sources}
    assert by["good"].ok and by["good"].raw == 3 and by["good"].kept == 2
    assert not by["broken"].ok and "site is down" in (by["broken"].error or "")
    assert by["keyed"].skipped_reason == "missing env: SOME_KEY"
    assert by["paused"].skipped_reason == "disabled: terms forbid it"
    assert (report.total_before_dedupe, report.total_after_dedupe) == (2, 1)

    latest = json.loads((root / "data" / "jobs-latest.json").read_text())
    assert latest["count"] == 1
    assert "description" not in json.dumps(latest)
    assert latest["jobs"][0]["techs"] == ["Django", "PostgreSQL", "Python"]
    history = json.loads((root / "data" / "history" / f"{iso_week(TODAY)}.json").read_text())
    assert history["total"] == 1 and history["by_tech"]["Python"] == 1
    assert json.loads((root / "data" / "last-run.json").read_text())["total_after_dedupe"] == 1

    text = format_report(report)
    assert "FAILED" in text and "total after dedupe:  1" in text


async def test_first_seen_is_kept_between_runs(root: Path) -> None:
    await collect(root, today=date(2026, 11, 20))
    await collect(root, today=TODAY)
    latest = json.loads((root / "data" / "jobs-latest.json").read_text())
    assert latest["jobs"][0]["first_seen"] == "2026-11-20"


async def test_blocklist_env(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RADAR_BLOCKLIST", "acme")
    report = await collect(root, today=TODAY)
    assert report.total_after_dedupe == 0
    assert blocklist_pattern("") is None


async def test_build_site(root: Path) -> None:
    await collect(root, today=TODAY)
    out = build_site(root)
    for name in (
        "index.html",
        "app.js",
        "style.css",
        "data/jobs-latest.json",
        "data/last-run.json",
        "data/sources.json",
    ):
        assert (out / name).exists(), name
    sources = json.loads((out / "data" / "sources.json").read_text())
    assert sources["good"]["active"] is True
    assert sources["broken"]["active"] is False
    html = (out / "index.html").read_text()
    assert "JobPosting" not in html  # no structured data (Himalayas terms)
