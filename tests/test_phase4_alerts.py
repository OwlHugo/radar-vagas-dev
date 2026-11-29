"""Job alerts: profile matching, issue body, RSS and the issue upsert."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import httpx

from radar.alerts import (
    ISSUE_PREFIX,
    issue_body,
    load_profiles,
    rss,
    select,
    upsert_issue,
    write_feeds,
)
from radar.models import Job, Workplace

ROOT = Path(__file__).resolve().parents[1]


def job(i: int, title: str, wp: Workplace = Workplace.REMOTE, **kw: object) -> Job:
    return Job(
        id=f"j{i}",
        sources=["lever"],
        urls={"lever": f"https://x/{i}"},
        url=f"https://x/{i}",
        title=title,
        company="Acme & Co",
        first_seen=date(2026, 11, 28),
        workplace=wp,
        **kw,  # type: ignore[arg-type]
    )


JOBS = [
    job(
        1,
        "Solutions Engineer (Brazil)",
        salary_min=9000,
        salary_currency="BRL",
        salary_period="month",
    ),
    job(2, "Engenheiro de Pré-Vendas"),
    job(3, "Forward Deployed Engineer"),
    job(4, "Analista de Implantação de Sistemas"),
    job(5, "Engenheiro de IA Aplicada"),
    job(6, "Sales Engineer", Workplace.ONSITE),
    job(7, "Backend Developer"),
]


def test_initial_profile_matches_pt_and_en_titles_remote_only() -> None:
    (profile,) = load_profiles(ROOT / "config" / "alerts.yaml")
    assert [j.id for j in select(JOBS, profile)] == ["j1", "j2", "j3", "j4", "j5"]


def test_issue_body_lists_title_company_salary_link() -> None:
    (profile,) = load_profiles(ROOT / "config" / "alerts.yaml")
    body = issue_body(profile, select(JOBS, profile), date(2026, 11, 29))
    assert "Solutions Engineer (Brazil) | Acme & Co | BRL 9.000/mês | [abrir](https://x/1)" in body
    assert "5 vagas novas" in body


def test_rss_is_valid_xml() -> None:
    (profile,) = load_profiles(ROOT / "config" / "alerts.yaml")
    root = ET.fromstring(rss(profile, select(JOBS, profile), "https://example.org/"))
    assert len(root.findall("./channel/item")) == 5


def test_write_feeds(tmp_path: Path) -> None:
    (path,) = write_feeds(ROOT, JOBS, tmp_path)
    assert path.name == "pre-vendas-tecnico.xml" and "<rss" in path.read_text()


def test_upsert_creates_then_edits_the_same_issue() -> None:
    issues: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            page = int(request.url.params["page"])
            return httpx.Response(200, json=issues if page == 1 else [])
        if request.method == "POST":
            data = json.loads(request.content)
            issues.append({"number": 42, "title": data["title"], "body": data["body"]})
            return httpx.Response(201, json=issues[-1])
        issues[0]["body"] = json.loads(request.content)["body"]
        return httpx.Response(200, json=issues[0])

    client = httpx.Client(transport=httpx.MockTransport(handler))
    title = ISSUE_PREFIX + "x"
    assert upsert_issue(client, "o/r", title, "a") == ("created", 42)
    assert upsert_issue(client, "o/r", title, "b") == ("updated", 42)
    assert len(issues) == 1 and issues[0]["body"] == "b"
