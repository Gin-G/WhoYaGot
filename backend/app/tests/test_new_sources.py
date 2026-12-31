"""The NBA, NHL, Premier League and golf adapters, on cut-down copies of real answers."""

import httpx
import pytest

from database.models import Player
from services.matchmaking import create_matchup
from services.sources import all_sources, colours, get_source
from services.sources.base import SourceUnavailable
from services.sync import sync_league


def _name(text):
    return {"default": text}


def _skater(pid, code="C", **bio):
    return {"id": pid, "firstName": _name("Skater"), "lastName": _name(str(pid)), "positionCode": code, **bio}


def _espn_player(pid, position, **bio):
    return {"id": pid, "displayName": f"Player {pid}", "position": {"abbreviation": position}, **bio}


def _golfer(pid, name, points, code="USA", code2="US"):
    return {"pointsAverage": points, "player": {
        "id": pid, "fullName": name, "birthDate": "1996-06-21T00:00:00",
        "country": {"name": code, "code3": code, "code2": code2}}}


def _footballer(code, position, cost, minutes=0, **more):
    return {"id": code + 1000, "code": code, "first_name": "First", "second_name": str(code), "known_name": "",
            "element_type": position, "team": 1, "status": "a", "removed": False, "now_cost": cost,
            "minutes": minutes, "squad_number": None, "birth_date": "1997-12-19", **more}


STANDINGS = {"standings": [
    {"teamAbbrev": _name(a), "teamName": _name(a), "teamLogo": f"{a}.svg", "conferenceName": "Western",
     "divisionName": "Central", "seasonId": 20262027} for a in ("COL", "DAL")]}
ANSWERS = {
    "/standings/now": STANDINGS,
    "/roster/COL/current": {"forwards": [_skater(1, heightInInches=73), _skater(2, "L")],
                            "goalies": [_skater(3, "G")]},
    "/roster/DAL/current": {"defensemen": [_skater(4, "D")]},
    "/club-stats/COL/now": {"skaters": [{"playerId": 1, "gamesPlayed": 10, "avgTimeOnIcePerGame": 1200.0}],
                            "goalies": [{"playerId": 3, "timeOnIce": 30000}]},
    # Player 1 came from Dallas during the season
    "/club-stats/DAL/now": {"skaters": [{"playerId": 1, "gamesPlayed": 5, "avgTimeOnIcePerGame": 1000.0}]},
    "/nba/teams": {"sports": [{"leagues": [{"teams": [{"team": {
        "id": "7", "abbreviation": "DEN", "displayName": "Denver Nuggets", "color": "0e2240",
        "alternateColor": "fec524", "logos": [{"href": "den.png"}]}}]}]}]},
    "/teams/7/roster": {"season": {"year": 2027}, "athletes": [
        _espn_player("15", "C", jersey="15", height=83.0, dateOfBirth="1995-02-19T08:00Z"),
        _espn_player("16", "PF", jersey="00"), _espn_player("17", "G")]},
    "/nba/statistics/byathlete": {
        "categories": [{"name": "general", "names": ["avgFouls", "gamesPlayed", "avgMinutes"]}],
        "athletes": [{"athlete": {"id": "15"}, "categories": [{"name": "general", "values": [2.0, 30.0, 35.0]}]}]},
    "/bootstrap-static/": {
        "teams": [{"id": 1, "code": 3, "short_name": "ARS", "name": "Arsenal"}],
        "events": [{"deadline_time": "2026-08-21T17:30:00Z"}],
        "elements": [_footballer(10, 2, 84, 1620, known_name="Gabriel Magalhães"), _footballer(11, 4, 150),
                     _footballer(12, 4, 150, 90), _footballer(13, 3, 90, status="u")]},
    "/getRankings": {"rankingsList": [_golfer(1, "Ludvig Åberg", 6.0, "SWE", "SE"), _golfer(2, "Tommy Fleetwood", 5.0, "ENG", "")]},
    "/golf/pga/statistics/byathlete": {"pagination": {"pages": 1}, "athletes": [
        {"athlete": {"displayName": "Ludvig Aberg", "headshot": {"href": "aberg.png"}}}]},
}


@pytest.fixture
def feeds(monkeypatch):
    """Answer each address from ANSWERS; change the copy to break something."""
    answers = dict(ANSWERS)

    def get(self, url, **_):
        body = next((v for k, v in answers.items() if str(url).endswith(k)), None)
        return httpx.Response(200 if body is not None else 503, json=body, request=httpx.Request("GET", url))
    monkeypatch.setattr(httpx.Client, "get", get)
    return answers


def _players(league):
    return {p.external_id: p for p in get_source(league).fetch_players()}


def test_hockey(feeds):
    players = _players("nhl")
    assert {i: (p.position, p.team_abbr) for i, p in players.items()} == {
        "1": ("C", "COL"), "2": ("LW", "COL"), "3": ("G", "COL"), "4": ("D", "DAL")}
    assert players["1"].usage == 17000  # both clubs' ice time
    assert players["1"].height == "6-1" and players["1"].season == 2026
    assert players["4"].usage is None
    assert get_source("nhl").fetch_teams()[0].color == "#6F263D"


def test_basketball(feeds):
    players = _players("nba")
    assert [p.position for p in players.values()] == ["C", "F", "G"]
    star = players["15"]
    assert (star.usage, star.height, star.jersey_number, star.birth_date, star.season) == (
        1050, "6-11", 15, "1995-02-19", 2026)
    assert get_source("nba").fetch_teams()[0].color == "#0E2240"


def test_soccer(feeds):
    players = _players("epl")
    assert set(players) == {"10", "11", "12"}  # 13 has left
    assert players["10"].name == "Gabriel Magalhães" and players["11"].name == "First 11"
    assert players["12"].usage > players["11"].usage > players["10"].usage


def test_golf(feeds):
    players = _players("golf")
    assert players["1"].headshot_url == "aberg.png" and players["2"].headshot_url is None
    logos = {t.abbr: t.logo_url for t in get_source("golf").fetch_teams()}
    assert logos == {"SWE": "https://flagcdn.com/se.svg", "ENG": "https://flagcdn.com/gb-eng.svg"}


def test_golf_without_photos_is_still_golf(feeds):
    del feeds["/golf/pga/statistics/byathlete"]
    assert len(_players("golf")) == 2


@pytest.mark.parametrize("league, broken", [
    ("nhl", "/roster/DAL/current"), ("nba", "/teams/7/roster"), ("epl", "/bootstrap-static/"), ("golf", "/getRankings")])
def test_a_feed_that_fails_part_way_changes_nothing(db, feeds, league, broken):
    sync_league(db, league)
    before = db.query(Player).filter(Player.active.is_(True)).count()
    del feeds[broken]
    with pytest.raises((httpx.HTTPError, SourceUnavailable)):
        sync_league(db, league)
    assert db.query(Player).filter(Player.active.is_(True)).count() == before > 0


def test_a_league_with_one_position_can_always_be_dealt(db, feeds):
    sync_league(db, "golf")
    for _ in range(20):
        matchup, a, b = create_matchup(db, "golf")
        assert a.id != b.id and matchup.position == "GOLFER"


def test_every_league_is_ready_to_deal():
    assert [s.league for s in all_sources()] == ["nfl", "nba", "nhl", "mlb", "epl", "golf"]
    for source in all_sources():
        assert set(source.pool_depth) == set(source.core_depth) == set(source.positions)
        assert all(source.core_depth[p] < source.pool_depth[p] for p in source.positions)


def test_every_colour_is_a_colour():
    import re
    for clubs in colours.COLOURS.values():
        assert all(re.fullmatch("#[0-9A-F]{6}", c) for pair in clubs.values() for c in pair)
