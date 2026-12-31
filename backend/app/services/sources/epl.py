#!/usr/bin/env python3
"""Premier League source, backed by the official Fantasy Premier League feed. Public, no key.

One call answers with every club and every player.
"""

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
from services.sources.colours import paint

API = os.getenv("FPL_API_URL", "https://fantasy.premierleague.com/api")
MEDIA = "https://resources.premierleague.com/premierleague25"
POSITIONS = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}


class EPLSource(PlayerSource):
    league = "epl"
    display_name = "Soccer"
    positions = ["GK", "DEF", "MID", "FWD"]
    pool_depth = parse_depth(os.getenv("EPL_POOL_DEPTH", "GK=30,DEF=110,MID=130,FWD=50"))
    core_depth = parse_depth(os.getenv("EPL_CORE_DEPTH", "GK=18,DEF=56,MID=64,FWD=30"))

    def _load(self) -> dict:
        with httpx.Client(timeout=UPSTREAM_TIMEOUT) as client:
            response = client.get(f"{API}/bootstrap-static/")
            response.raise_for_status()
            payload = response.json()
        if not payload.get("teams") or not payload.get("elements"):
            raise SourceUnavailable("the Premier League feed is empty")
        return payload

    def fetch_teams(self) -> list[SourceTeam]:
        return paint(self.league, [
            SourceTeam(abbr=club["short_name"], name=club["name"], logo_url=f"{MEDIA}/badges/{club['code']}.svg")
            for club in self._load()["teams"]
        ])

    def fetch_players(self, season: Optional[int] = None) -> list[SourcePlayer]:
        """This season's squads: the feed has no other, so `season` is not used."""
        payload = self._load()
        clubs = {club["id"]: club["short_name"] for club in payload["teams"]}
        year = int(payload["events"][0]["deadline_time"][:4])
        players = []
        for person in payload["elements"]:
            position = POSITIONS.get(person["element_type"])
            # "u" has left the club, on loan or for good.
            if position is None or person["status"] == "u" or person.get("removed"):
                continue
            players.append(SourcePlayer(
                # `code` stays with a player for life; `id` is dealt again every summer.
                external_id=str(person["code"]),
                name=person.get("known_name") or f"{person['first_name']} {person['second_name']}",
                position=position,
                team_abbr=clubs.get(person["team"]),
                headshot_url=f"{MEDIA}/photos/players/110x140/{person['code']}.png",
                jersey_number=person.get("squad_number"),
                birth_date=person.get("birth_date"),
                season=year,
                # Price first: it says who anyone would pick, in August as well
                # as in May. Minutes only order players at the same price.
                usage=person["now_cost"] + person["minutes"] / 10000,
            ))
        if not players:
            raise SourceUnavailable("the Premier League feed lists no available players")
        return players


register(EPLSource())
