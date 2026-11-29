"""Expected behaviour of the analysis exercises. They are xfail until implemented."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from radar.analysis.monthly import monthly_report, weeks_of_month

pytestmark = pytest.mark.xfail(raises=NotImplementedError, reason="exercise for the author")


def write_week(d: Path, week: str, by_tech: dict[str, int], **extra: object) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{week}.json").write_text(json.dumps({"week": week, "by_tech": by_tech, **extra}))


def test_weeks_of_month() -> None:
    assert weeks_of_month(2026, 11) == ["2026-45", "2026-46", "2026-47", "2026-48"]


def test_monthly_report(tmp_path: Path) -> None:
    write_week(tmp_path, "2026-47", {"Python": 10}, total=40)
    write_week(tmp_path, "2026-48", {"Python": 12}, total=42)
    text = monthly_report(tmp_path, 2026, 11)
    assert text.startswith("# ")
    assert "Python" in text
    with pytest.raises(FileNotFoundError):
        monthly_report(tmp_path, 2025, 1)
