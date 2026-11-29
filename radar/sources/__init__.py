"""Source registry. Enable/disable sources in config/sources.yaml."""

from __future__ import annotations

from radar.sources.adzuna import AdzunaSource
from radar.sources.ashby import AshbySource
from radar.sources.base import RunContext, Source
from radar.sources.geekhunter import GeekHunterSource
from radar.sources.github_issues import GithubIssuesSource
from radar.sources.greenhouse import GreenhouseSource
from radar.sources.gupy import GupySource
from radar.sources.hackernews import HackerNewsSource
from radar.sources.himalayas import HimalayasSource
from radar.sources.inhire import InhireSource
from radar.sources.jooble import JoobleSource
from radar.sources.lever import LeverSource
from radar.sources.programathor import ProgramathorSource
from radar.sources.recrutei import RecruteiSource
from radar.sources.remotar import RemotarSource
from radar.sources.remoteok import RemoteOkSource
from radar.sources.remotive import RemotiveSource
from radar.sources.vagas123 import Vagas123Source

ALL_SOURCES: dict[str, type[Source]] = {
    cls.name: cls
    for cls in (
        GupySource,
        RemotarSource,
        RecruteiSource,
        Vagas123Source,
        InhireSource,
        GeekHunterSource,
        GreenhouseSource,
        LeverSource,
        AshbySource,
        HimalayasSource,
        RemoteOkSource,
        RemotiveSource,
        HackerNewsSource,
        GithubIssuesSource,
        ProgramathorSource,
        AdzunaSource,
        JoobleSource,
    )
}

__all__ = ["ALL_SOURCES", "RunContext", "Source"]
