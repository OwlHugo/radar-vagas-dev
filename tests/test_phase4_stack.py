"""'Quanto vale minha stack' (radar/site_template/stack.js), run with node."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
STACK = Path(__file__).resolve().parents[1] / "radar" / "site_template" / "stack.js"
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")


def run(expr: str) -> object:
    script = f"const S = require({json.dumps(str(STACK))}); console.log(JSON.stringify({expr}));"
    out = subprocess.run([NODE or "node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def job(techs: list[str], **kw: object) -> dict[str, object]:
    base: dict[str, object] = {
        "techs": techs,
        "level": "mid",
        "english": "no",
        "workplace": "remote",
    }
    return base | kw


JOBS = [
    job(["Python"], salary_min=8000, salary_currency="BRL", salary_period="month"),
    job(["Python", "Django"], salary_min=10000, salary_currency="BRL", salary_period="month"),
    job(["Python", "AWS", "Docker"], salary_min=12000, salary_currency="BRL"),
    job(["Go", "AWS"]),
    job(["Python"], english="yes", salary_min=60000, salary_currency="USD", salary_period="year"),
    job(["Python"], level="senior"),
    job(["Python"], workplace="onsite"),
]


def test_matches_and_salary() -> None:
    p = {"techs": ["Python"], "level": "mid", "english": True, "workplace": ["remote"]}
    r = run(f"S.stackValue({json.dumps(JOBS)}, {json.dumps(p)})")
    assert isinstance(r, dict)
    # Python, Python+Django (1/2), Python+USD; not 3 techs (1/3), Go, senior, onsite
    assert r["matches"] == 3
    assert r["brl"]["n"] == 2 and r["brl"]["median"] == 9000
    assert r["usd"]["n"] == 1 and r["usd"]["median"] == 60000


def test_no_english_drops_jobs_that_ask_for_it() -> None:
    p = {"techs": ["Python"], "english": False}
    assert run(f"S.stackValue({json.dumps(JOBS)}, {json.dumps(p)}).matches") == 4


def test_next_tech_is_the_one_that_adds_most_jobs() -> None:
    p = {"techs": ["Python"], "level": "mid", "english": True, "workplace": ["remote"]}
    nxt = run(f"S.stackValue({json.dumps(JOBS)}, {json.dumps(p)}).next")
    assert isinstance(nxt, list)
    # AWS: unlocks Python+AWS+Docker (2/3) and Go+AWS (1/2) -> +2
    assert nxt[0]["tech"] == "AWS" and nxt[0]["gain"] == 2 and nxt[0]["median_brl"] == 10000


def test_empty_profile_matches_nothing() -> None:
    r = run(f"S.stackValue({json.dumps(JOBS)}, {{techs: []}})")
    assert isinstance(r, dict)
    assert r["matches"] == 0 and r["next"] == []
