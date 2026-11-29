"""Monthly report: a short Markdown summary built from the weeks of one month."""

from __future__ import annotations

from pathlib import Path


def weeks_of_month(year: int, month: int) -> list[str]:
    """ISO weeks ("YYYY-WW") whose Thursday falls inside the month."""
    raise NotImplementedError


def monthly_report(history_dir: Path, year: int, month: int) -> str:
    """Markdown with: total jobs per week, top 10 technologies of the month with change vs the
    previous month, remote x hybrid x on-site share, CLT x PJ x contractor share, and how many
    jobs informed a salary. Raises ``FileNotFoundError`` if no week of the month exists."""
    raise NotImplementedError
