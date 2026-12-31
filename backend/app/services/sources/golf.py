#!/usr/bin/env python3
"""Golf source: the Official World Golf Ranking, with photos from ESPN. Public, no key.

Golfers have no club and no position. They play under a flag, so countries stand
in for teams, and the league has one position.
"""

import logging
import os
import unicodedata
from typing import Optional

import httpx

from config import UPSTREAM_TIMEOUT
from services.sources.base import (
    PlayerSource,
    SourcePlayer,
    SourceTeam,
    SourceUnavailable,
    register,
)
from services.sources.colours import paint

logger = logging.getLogger(__name__)

API = os.getenv("OWGR_API_URL", "https://apiweb.owgr.com/api/owgr/rankings/getRankings")
ESPN = "https://site.api.espn.com/apis/common/v3/sports/golf/pga/statistics/byathlete"
# The home nations have flags but no two-letter code in the feed.
FLAGS = {"ENG": "gb-eng", "SCO": "gb-sct", "WAL": "gb-wls", "NIR": "gb-nir"}


def _plain(name: str) -> str:
    """Åberg and Aberg, Højgaard and Hojgaard: the two feeds spell names differently."""
    name = name.lower().translate(str.maketrans({"ø": "o", "æ": "ae", "ß": "ss", "ł": "l"}))
    return "".join(c for c in unicodedata.normalize("NFD", name) if c.isalnum())


class GolfSource(PlayerSource):
    league = "golf"
    display_name = "Golf"
    positions = ["GOLFER"]
    pool_depth = {"GOLFER": int(os.getenv("GOLF_POOL_DEPTH", "150"))}
    core_depth = {"GOLFER": int(os.getenv("GOLF_CORE_DEPTH", "70"))}

    def _rankings(self) -> list[dict]:
        with httpx.Client(timeout=UPSTREAM_TIMEOUT) as client:
            response = client.get(API, params={
                "pageSize": 200, "pageNumber": 1, "regionId": 0, "countryId": 0, "sortString": "Rank ASC"})
            response.raise_for_status()
            rows = response.json().get("rankingsList") or []
        if not rows:
            raise SourceUnavailable("the world golf ranking is empty")
        return rows

    def _photos(self) -> dict[str, str]:
        """Photo by plain name. Nice to have, so a failure only costs the photos."""
        photos: dict[str, str] = {}
        try:
            with httpx.Client(timeout=UPSTREAM_TIMEOUT) as client:
                page = pages = 1
                while page <= min(pages, 10):
                    response = client.get(ESPN, params={"limit": 200, "page": page})
                    response.raise_for_status()
                    payload = response.json()
                    pages, page = payload["pagination"]["pages"], page + 1
                    for row in payload["athletes"]:
                        url = (row["athlete"].get("headshot") or {}).get("href")
                        if url:
                            photos[_plain(row["athlete"]["displayName"])] = url
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            logger.warning("no golf photos: %s", exc)
        return photos

    def fetch_teams(self) -> list[SourceTeam]:
        countries = {row["player"]["country"]["code3"]: row["player"]["country"] for row in self._rankings()}
        teams = []
        for code, country in countries.items():
            flag = FLAGS.get(code) or (country.get("code2") or "").lower()
            teams.append(SourceTeam(
                abbr=code, name=country["name"], logo_url=f"https://flagcdn.com/{flag}.svg" if flag else None))
        return paint(self.league, teams)

    def fetch_players(self, season: Optional[int] = None) -> list[SourcePlayer]:
        """Today's top 200, so `season` is not used."""
        rows, photos = self._rankings(), self._photos()
        return [
            SourcePlayer(
                external_id=str(row["player"]["id"]),
                name=row["player"]["fullName"],
                position="GOLFER",
                team_abbr=row["player"]["country"]["code3"],
                headshot_url=photos.get(_plain(row["player"]["fullName"])),
                birth_date=(row["player"].get("birthDate") or "")[:10] or None,
                usage=row["pointsAverage"],
            )
            for row in rows
        ]


register(GolfSource())
