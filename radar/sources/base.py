"""Collector interface. Every source exposes the same coroutine: ``fetch() -> list[RawJob]``."""

from __future__ import annotations

import html
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, ClassVar

from radar.models import RawJob
from radar.net import Http

# Search terms for boards whose search only matches titles (or that cap results per query).
DEV_TERMS_PT: list[str] = [
    "desenvolvedor",
    "programador",
    "engenheiro de software",
    "software engineer",
    "back-end",
    "backend",
    "front-end",
    "frontend",
    "full stack",
    "fullstack",
    "dados",
    "engenheiro de dados",
    "cientista de dados",
    "devops",
    "sre",
    "mobile",
    "android",
    "ios",
    "flutter",
    "qa",
    "testes",
    "python",
    "node",
    "java",
    "php",
    ".net",
    "c#",
    "react",
    "angular",
    "vue",
    "golang",
    "ruby",
    "kotlin",
    "typescript",
    "javascript",
    "machine learning",
    "inteligencia artificial",
    "cloud",
    "arquiteto de software",
    "tech lead",
]

DEV_TERMS_EN: list[str] = [
    "software engineer",
    "developer",
    "backend",
    "frontend",
    "full stack",
    "devops",
    "data engineer",
    "machine learning",
    "mobile",
    "qa",
    "python",
    "javascript",
    "react",
    "node",
    "java",
    "golang",
]


@dataclass
class RunContext:
    today: date
    state: dict[str, Any] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)
    env: dict[str, str] = field(default_factory=dict)


class Source(ABC):
    """Base collector. Subclasses set ``name`` and implement ``fetch``."""

    name: ClassVar[str]
    #: short attribution text shown on the page when the source requires it
    attribution: ClassVar[str | None] = None
    homepage: ClassVar[str] = ""
    #: env vars needed; when missing the source is skipped (not a failure)
    required_env: ClassVar[tuple[str, ...]] = ()

    def __init__(self, http: Http, ctx: RunContext) -> None:
        self.http = http
        self.ctx = ctx

    def missing_env(self) -> list[str]:
        return [k for k in self.required_env if not self.ctx.env.get(k)]

    @abstractmethod
    async def fetch(self) -> list[RawJob]:
        """Collect raw postings. Raise on hard failure; the runner isolates it."""


_TAG = re.compile(r"<[^>]+>")


def strip_html(text: str | None) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"(?i)<\s*/?\s*(?:br|p|li|h\d|div|ul|ol|tr)\b[^>]*>", "\n", text)
    text = _TAG.sub(" ", text)
    text = html.unescape(text).replace("\xa0", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r" *\n[ \n]*", "\n", text).strip()


def parse_date(value: Any) -> date | None:
    """Accept ISO strings, dd/mm/yyyy, epoch seconds or milliseconds."""
    if value is None or value == "":
        return None
    if isinstance(value, int | float):
        ts = float(value)
        if ts > 1e11:
            ts /= 1000
        return datetime.fromtimestamp(ts, tz=UTC).date()
    s = str(value).strip()
    m = re.match(r"^(\d{2})/(\d{2})/(\d{4})", s)
    if m:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None
