#!/usr/bin/env python3
"""NBA source, backed by ESPN's public API: the NBA's own refuses servers. No key."""

import os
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

API = os.getenv("ESPN_API_URL", "https://site.api.espn.com/apis")
# ESPN files nearly everyone as a guard, a forward or a centre, and only a
# handful more finely, so the finer ones fold in.
POSITIONS = {"G": "G", "PG": "G", "SG": "G", "F": "F", "SF": "F", "PF": "F", "C": "C"}


def _colour(value: Optional[str]) -> Optional[str]:
    return f"#{value.upper()}" if value else None


def _minutes(payload: dict) -> dict[str, float]:
    """Minutes played this season by player id. Values are named by the header, not in place."""
    header = next((c for c in payload.get("categories") or [] if c["name"] == "general"), None)
    if header is None:
        return {}
    games, average = header["names"].index("gamesPlayed"), header["names"].index("avgMinutes")
    played = {}
    for row in payload.get("athletes") or []:
        line = next((c["values"] for c in row["categories"] if c["name"] == "general"), None)
        if line and line[games] is not None and line[average] is not None:
            played[row["athlete"]["id"]] = line[games] * line[average]
    return played


class NBASource(PlayerSource):
    league = "nba"
    display_name = "NBA"
    positions = ["G", "F", "C"]
    # A 12-team league drafts about 160; the pool holds most rotations.
    pool_depth = parse_depth(os.getenv("NBA_POOL_DEPTH", "G=120,F=110,C=50"))
    core_depth = parse_depth(os.getenv("NBA_CORE_DEPTH", "G=66,F=64,C=30"))

    def _get(self, client: httpx.Client, path: str, **params) -> dict:
        response = client.get(f"{API}{path}", params=params)
        response.raise_for_status()
        return response.json()

    def _teams(self, client: httpx.Client) -> list[dict]:
        payload = self._get(client, "/site/v2/sports/basketball/nba/teams")
        try:
            teams = [entry["team"] for entry in payload["sports"][0]["leagues"][0]["teams"]]
        except (KeyError, IndexError):
            teams = []
        if not teams:
            raise SourceUnavailable("ESPN returned no NBA teams")
        return teams

    def fetch_teams(self) -> list[SourceTeam]:
        with httpx.Client(timeout=UPSTREAM_TIMEOUT) as client:
            teams = self._teams(client)
        return [
            SourceTeam(
                abbr=team["abbreviation"],
                name=team["displayName"],
                color=_colour(team.get("color")),
                color2=_colour(team.get("alternateColor")),
                logo_url=next((logo["href"] for logo in team.get("logos") or []), None),
            )
            for team in teams
        ]

    def fetch_players(self, season: Optional[int] = None) -> list[SourcePlayer]:
        """Today's rosters: `season` is not used. ESPN names a season for the year it ends."""
        with httpx.Client(timeout=UPSTREAM_TIMEOUT) as client:
            minutes = _minutes(self._get(
                client, "/common/v3/sports/basketball/nba/statistics/byathlete",
                limit=1000, isqualified="false"))
            rosters = [
                (team["abbreviation"], self._get(client, f"/site/v2/sports/basketball/nba/teams/{team['id']}/roster"))
                for team in self._teams(client)
            ]

        players = []
        for abbr, roster in rosters:
            for person in roster.get("athletes") or []:
                position = POSITIONS.get((person.get("position") or {}).get("abbreviation"))
                if position is None:
                    continue
                inches = int(person.get("height") or 0)
                number = person.get("jersey") or ""
                players.append(SourcePlayer(
                    external_id=person["id"],
                    name=person["displayName"],
                    position=position,
                    team_abbr=abbr,
                    headshot_url=(person.get("headshot") or {}).get("href"),
                    jersey_number=int(number) if number.isdigit() else None,
                    height=f"{inches // 12}-{inches % 12}" if inches else None,
                    weight=person.get("weight"),
                    college=(person.get("college") or {}).get("name"),
                    years_exp=(person.get("experience") or {}).get("years"),
                    birth_date=(person.get("dateOfBirth") or "")[:10] or None,
                    season=(roster.get("season") or {}).get("year", 0) - 1 or None,
                    usage=minutes.get(person["id"]),
                ))
        if not players:
            raise SourceUnavailable("ESPN returned no NBA players")
        return players


register(NBASource())
