#!/usr/bin/env python3
"""
Team colours, which are data rather than something a feed can be asked for.

The NFL's upstream ships them with the rest of a club's row. MLB's does not —
the Stats API knows everything about a team except what colour it is — and the
leagues after it will be one or the other. So the ones nobody serves live here,
in one place, keyed by the abbreviation that league's own feed uses. That is
not always the one a fan would write: Arizona's baseball club answers to AZ.

They matter more than decoration. Two clubs on a stage are told apart by their
colours before either name is read, and a league without them is two grey
rectangles asking a question.

Adding a league is adding a dict. Nothing here is a fallback for a feed that
already answers — a club keeps whatever its own source gave it, and these only
fill the gaps.
"""

from typing import Iterable, Optional

from services.sources.base import SourceTeam

COLOURS: dict[str, dict[str, tuple[str, str]]] = {
    # MLB's Stats API serves no colours at all, so all thirty are on file.
    "mlb": {
        "AZ": ("#A71930", "#E3D4AD"),
        "ATH": ("#003831", "#EFB21E"),
        "ATL": ("#CE1141", "#13274F"),
        "BAL": ("#DF4601", "#000000"),
        "BOS": ("#BD3039", "#0C2340"),
        "CHC": ("#0E3386", "#CC3433"),
        "CIN": ("#C6011F", "#000000"),
        "CLE": ("#00385D", "#E50022"),
        "COL": ("#33006F", "#C4CED4"),
        "CWS": ("#27251F", "#C4CED4"),
        "DET": ("#0C2340", "#FA4616"),
        "HOU": ("#002D62", "#EB6E1F"),
        "KC": ("#004687", "#BD9B60"),
        "LAA": ("#BA0021", "#003263"),
        "LAD": ("#005A9C", "#EF3E42"),
        "MIA": ("#00A3E0", "#EF3340"),
        "MIL": ("#12284B", "#FFC52F"),
        "MIN": ("#002B5C", "#D31145"),
        "NYM": ("#002D72", "#FF5910"),
        "NYY": ("#0C2340", "#C4CED3"),
        "PHI": ("#E81828", "#002D72"),
        "PIT": ("#27251F", "#FDB827"),
        "SD": ("#2F241D", "#FFC425"),
        "SEA": ("#0C2C56", "#005C5C"),
        "SF": ("#FD5A1E", "#27251F"),
        "STL": ("#C41E3A", "#0C2340"),
        "TB": ("#092C5C", "#8FBCE6"),
        "TEX": ("#003278", "#C0111F"),
        "TOR": ("#134A8E", "#E8291C"),
        "WSH": ("#AB0003", "#14225A"),
    },
    "nhl": {
        "ANA": ("#F47A38", "#B9975B"), "BOS": ("#FFB81C", "#000000"), "BUF": ("#003087", "#FFB81C"),
        "CAR": ("#CE1126", "#000000"), "CBJ": ("#002654", "#CE1126"), "CGY": ("#D2001C", "#FAAF19"),
        "CHI": ("#CF0A2C", "#000000"), "COL": ("#6F263D", "#236192"), "DAL": ("#006847", "#8F8F8C"),
        "DET": ("#CE1126", "#FFFFFF"), "EDM": ("#041E42", "#FF4C00"), "FLA": ("#041E42", "#C8102E"),
        "LAK": ("#111111", "#A2AAAD"), "MIN": ("#154734", "#A6192E"), "MTL": ("#AF1E2D", "#192168"),
        "NJD": ("#CE1126", "#000000"), "NSH": ("#FFB81C", "#041E42"), "NYI": ("#00539B", "#F47D30"),
        "NYR": ("#0038A8", "#CE1126"), "OTT": ("#C52032", "#C2912C"), "PHI": ("#F74902", "#000000"),
        "PIT": ("#000000", "#FCB514"), "SEA": ("#001628", "#99D9D9"), "SJS": ("#006D75", "#EA7200"),
        "STL": ("#002F87", "#FCB514"), "TBL": ("#002868", "#FFFFFF"), "TOR": ("#00205B", "#FFFFFF"),
        "UTA": ("#6CACE4", "#010101"), "VAN": ("#00205B", "#00843D"), "VGK": ("#B4975A", "#333F42"),
        "WPG": ("#041E42", "#004C97"), "WSH": ("#C8102E", "#041E42"),
    },
    # Three clubs change every summer, so the ones that come and go are here too.
    "epl": {
        "ARS": ("#EF0107", "#063672"), "AVL": ("#670E36", "#95BFE5"), "BHA": ("#0057B8", "#FFFFFF"),
        "BOU": ("#DA291C", "#000000"), "BRE": ("#E30613", "#FBB800"), "BUR": ("#6C1D45", "#99D6EA"),
        "CHE": ("#034694", "#DBA111"), "COV": ("#59CBE8", "#000000"), "CRY": ("#1B458F", "#C4122E"),
        "EVE": ("#003399", "#FFFFFF"), "FUL": ("#000000", "#CC0000"), "HUL": ("#F5A12D", "#000000"),
        "IPS": ("#3A64A3", "#DE2C37"), "LEE": ("#1D428A", "#FFCD00"), "LEI": ("#003090", "#FDBE11"),
        "LIV": ("#C8102E", "#00B2A9"), "MCI": ("#6CABDD", "#1C2C5B"), "MUN": ("#DA291C", "#FBE122"),
        "NEW": ("#241F20", "#FFFFFF"), "NFO": ("#DD0000", "#FFFFFF"), "SOU": ("#D71920", "#130C0E"),
        "SUN": ("#EB172B", "#211E1E"), "TOT": ("#132257", "#FFFFFF"), "WHU": ("#7A263A", "#1BB1E7"),
        "WOL": ("#FDB913", "#231F20"),
    },
    # Countries. The rest of the world plays in the page's default grey.
    "golf": {
        "ARG": ("#6CACE4", "#FFB81C"), "AUS": ("#00843D", "#FFCD00"), "AUT": ("#C8102E", "#FFFFFF"),
        "BEL": ("#EF3340", "#FDDA24"), "CAN": ("#D80621", "#FFFFFF"), "CHL": ("#0039A6", "#D52B1E"),
        "CHN": ("#DE2910", "#FFDE00"), "COL": ("#003893", "#FCD116"), "DEU": ("#111111", "#DD0000"),
        "DNK": ("#C8102E", "#FFFFFF"), "ENG": ("#CE1124", "#FFFFFF"), "ESP": ("#AA151B", "#F1BF00"),
        "FIN": ("#002F6C", "#FFFFFF"), "FRA": ("#0055A4", "#EF4135"), "IRL": ("#169B62", "#FF883E"),
        "ITA": ("#008C45", "#CD212A"), "JPN": ("#BC002D", "#FFFFFF"), "KOR": ("#0047A0", "#CD2E3A"),
        "MEX": ("#006341", "#C8102E"), "NIR": ("#00693E", "#FFFFFF"), "NLD": ("#F36C21", "#21468B"),
        "NOR": ("#BA0C2F", "#00205B"), "NZL": ("#111111", "#FFFFFF"), "PHL": ("#0038A8", "#FCD116"),
        "POL": ("#DC143C", "#FFFFFF"), "SCO": ("#005EB8", "#FFFFFF"), "SWE": ("#006AA7", "#FECC02"),
        "TWN": ("#000095", "#FE0000"), "USA": ("#0A3161", "#B31942"), "WAL": ("#C8102E", "#00B140"),
        "ZAF": ("#007749", "#FFB81C"), "ZWE": ("#006400", "#FFD200"),
    },
}


def colours_for(league: str, abbr: str) -> tuple[Optional[str], Optional[str]]:
    """The primary and secondary on file, or a pair of Nones."""
    return COLOURS.get(league.lower(), {}).get(abbr.upper(), (None, None))


def paint(league: str, teams: Iterable[SourceTeam]) -> list[SourceTeam]:
    """Fill in any colour the league's own feed did not supply.

    The feed wins where it answered: a club that ships its own colours is
    describing itself, and this file is only ever a stand-in for one that does
    not.
    """
    painted = []
    for team in teams:
        if team.color is None or team.color2 is None:
            primary, secondary = colours_for(league, team.abbr)
            team.color = team.color or primary
            team.color2 = team.color2 or secondary
        painted.append(team)
    return painted


def missing(league: str, abbrs: Iterable[str]) -> list[str]:
    """Which of these clubs have no colour on file and none of their own.

    Exists so a test can name them before a deploy does.
    """
    known = COLOURS.get(league.lower(), {})
    return sorted({a.upper() for a in abbrs} - set(known))
