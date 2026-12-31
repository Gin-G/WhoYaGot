#!/usr/bin/env python3
"""League source registry. Importing a source module registers it."""

from services.sources.base import (  # noqa: F401
    PlayerSource,
    SourcePlayer,
    SourceTeam,
    all_sources,
    get_source,
    register,
)
# In the order the tabs are shown.
from services.sources import nfl  # noqa: F401
from services.sources import nba  # noqa: F401
from services.sources import nhl  # noqa: F401
from services.sources import mlb  # noqa: F401
from services.sources import epl  # noqa: F401
from services.sources import golf  # noqa: F401

__all__ = [
    "PlayerSource",
    "SourcePlayer",
    "SourceTeam",
    "all_sources",
    "get_source",
    "register",
]
