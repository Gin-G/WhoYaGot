#!/usr/bin/env python3
"""NHL source, backed by the league's own web API (api-web.nhle.com). Public, no key."""

import os
from collections import defaultdict
from typing import Optional

import httpx

from config import UPSTREAM_TIMEOUT
from services.sources.base import (
    PlayerSource,
    SourcePlayer,
    SourceTeam,
    SourceUnavailable,
    parse_depth,
    register,
)
from services.sources.colours import paint

API = os.getenv("NHL_API_URL", "https://api-web.nhle.com/v1")
POSITIONS = {"C": "C", "L": "LW", "R": "RW", "D": "D", "G": "G"}


def _text(value) -> str:
    """Names come as {"default": "...", "fr": "..."}."""
    return ((value or {}).get("default") or "").strip()


class NHLSource(PlayerSource):
    league = "nhl"
    display_name = "NHL"
    positions = ["C", "LW", "RW", "D", "G"]
    # A 12-team league drafts about two centres, two of each wing, four
    # defenders and two goalies a side; the pool goes roughly twice as deep.
    pool_depth = parse_depth(os.getenv("NHL_POOL_DEPTH", "C=80,LW=64,RW=64,D=100,G=48"))
    core_depth = parse_depth(os.getenv("NHL_CORE_DEPTH", "C=48,LW=36,RW=36,D=56,G=28"))

    def _get(self, client: httpx.Client, path: str) -> dict:
        # Every "now" and "current" address redirects to a dated one.
        response = client.get(f"{API}{path}", follow_redirects=True)
        response.raise_for_status()
        return response.json()

    def _standings(self, client: httpx.Client) -> list[dict]:
        rows = self._get(client, "/standings/now").get("standings") or []
        if not rows:
            raise SourceUnavailable("the NHL returned no teams")
        return rows

    def fetch_teams(self) -> list[SourceTeam]:
        with httpx.Client(timeout=UPSTREAM_TIMEOUT) as client:
            rows = self._standings(client)
        return paint(self.league, [
            SourceTeam(
                abbr=_text(row["teamAbbrev"]),
                name=_text(row["teamName"]),
                conference=row.get("conferenceName"),
                division=row.get("divisionName"),
                logo_url=row.get("teamLogo"),
            )
            for row in rows
        ])

    def fetch_players(self, season: Optional[int] = None) -> list[SourcePlayer]:
        """Today's rosters: the feed has no other, so `season` is not used."""
        ice_time: dict[int, float] = defaultdict(float)
        rosters, year = {}, None
        with httpx.Client(timeout=UPSTREAM_TIMEOUT) as client:
            for row in self._standings(client):
                abbr = _text(row["teamAbbrev"])
                year = int(str(row["seasonId"])[:4])
                rosters[abbr] = self._get(client, f"/roster/{abbr}/current")
                stats = self._get(client, f"/club-stats/{abbr}/now")
                # Added up across clubs, for a player traded during the season.
                for line in stats.get("skaters") or []:
                    ice_time[line["playerId"]] += line["gamesPlayed"] * line["avgTimeOnIcePerGame"]
                for line in stats.get("goalies") or []:
                    ice_time[line["playerId"]] += line["timeOnIce"]

        players = []
        for abbr, roster in rosters.items():
            for person in [p for group in ("forwards", "defensemen", "goalies") for p in roster.get(group) or []]:
                position = POSITIONS.get(person.get("positionCode"))
                if position is None:
                    continue
                inches = person.get("heightInInches")
                players.append(SourcePlayer(
                    external_id=str(person["id"]),
                    name=f"{_text(person['firstName'])} {_text(person['lastName'])}",
                    position=position,
                    team_abbr=abbr,
                    headshot_url=person.get("headshot"),
                    jersey_number=person.get("sweaterNumber"),
                    height=f"{inches // 12}-{inches % 12}" if inches else None,
                    weight=person.get("weightInPounds"),
                    birth_date=person.get("birthDate"),
                    season=year,
                    usage=ice_time.get(person["id"]),
                ))
        if not players:
            raise SourceUnavailable("the NHL returned no rostered players")
        return players


register(NHLSource())
