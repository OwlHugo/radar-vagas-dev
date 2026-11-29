from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest

from radar.net import Http
from radar.sources.base import RunContext

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = date(2026, 11, 29)


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def fixture_json(name: str) -> Any:
    return json.loads(fixture_text(name))


@pytest.fixture
async def http() -> AsyncIterator[Http]:
    async with httpx.AsyncClient() as client:
        yield Http(client, attempts=2, rate_limit=False)


@pytest.fixture
def ctx() -> RunContext:
    return RunContext(today=TODAY)


@pytest.fixture(autouse=True)
def _no_fx_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never ask the Central Bank for the dollar rate."""
    monkeypatch.setenv("RADAR_FX", "off")
