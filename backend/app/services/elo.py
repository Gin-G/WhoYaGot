#!/usr/bin/env python3
"""
Elo ratings.

Two independent ladders share this math: a global one aggregating every user's
votes, and a per-user one that produces "your list". A vote updates both.

The scale is Elo's but the ratings are fitted, not stepped: a player's rating is
the one that best explains all of his picks together (Bradley-Terry). Stepping
by a K-factor weighed a pick by when it was made and spread a position by how
often it was dealt. On real picks, a board ordered that way agreed with 75% of
the ones it had not seen; this one agrees with 88%.
"""

import math
from collections import Counter
from typing import Iterable, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from config import ELO_BASE
from database.models import Player, PlayerRating, UserPlayerRating, Vote


# How firmly a rating is held to the average until picks say otherwise. Measured
# on 5,924 real picks with a tenth of them hidden: lower predicts very slightly
# better but spreads the numbers past anything readable.
PULL = 0.1

# Elo points per unit of log-odds: 400 points is ten to one.
SCALE = 400.0 / math.log(10.0)

# A game from one player's side: (opponent's rating, whether he was taken).
Game = tuple[float, bool]


def expected_score(rating_a: float, rating_b: float) -> float:
    """Probability A beats B."""
    return 1.0 / (1.0 + 10.0 ** ((rating_b - rating_a) / 400.0))


def fitted(rating: float, games: Iterable[Game], steps: int = 2) -> float:
    """The rating that best explains every pick this player has been in, given
    where his opponents stand. Newton's method, starting from `rating`."""
    met = [((opponent - ELO_BASE) / SCALE, won) for opponent, won in games]
    x = (rating - ELO_BASE) / SCALE
    for _ in range(steps):
        slope, curve = -2.0 * PULL * x, 2.0 * PULL
        for opponent, won in met:
            p = 1.0 / (1.0 + math.exp(opponent - x))
            slope += won - p
            curve += p * (1.0 - p)
        x += max(-1.5, min(1.5, slope / curve))
    return ELO_BASE + SCALE * x


def fit(picks: list[tuple[int, int]], start: Optional[dict[int, float]] = None) -> dict[int, float]:
    """Everyone's rating at once, from (winner, loser) pairs in any order.

    Each player is refitted against the rest until nobody moves. `start` is where
    they stand now, which only saves passes: the answer is the same without it.
    """
    met: dict[int, list[tuple[int, bool]]] = {}
    for winner, loser in picks:
        met.setdefault(winner, []).append((loser, True))
        met.setdefault(loser, []).append((winner, False))
    # Sorted, so the same picks always give the same numbers.
    order = sorted(met)
    start = start or {}
    ratings = {player: start.get(player, float(ELO_BASE)) for player in order}
    for _ in range(200):
        moved = 0.0
        for player in order:
            new = fitted(ratings[player], ((ratings[o], won) for o, won in met[player]), steps=1)
            moved = max(moved, abs(new - ratings[player]))
            ratings[player] = new
        if moved < 0.05:
            break
    return ratings


def _games(db: Session, player: Player, user_id: Optional[int]) -> list[tuple[int, float, bool]]:
    """Every pick on record this player was in, on one ladder: opponent, his rating, who won."""
    votes = db.query(Vote.winner_id, Vote.loser_id).filter(
        Vote.league == player.league,
        or_(Vote.winner_id == player.id, Vote.loser_id == player.id),
    )
    ladder = PlayerRating
    if user_id is not None:
        votes, ladder = votes.filter(Vote.user_id == user_id), UserPlayerRating
    met = [(l, True) if w == player.id else (w, False) for w, l in votes]
    held = db.query(ladder.player_id, ladder.rating).filter(ladder.player_id.in_({o for o, _ in met}))
    if user_id is not None:
        held = held.filter(UserPlayerRating.user_id == user_id)
    ratings = dict(held.all())
    return [(opponent, ratings.get(opponent, float(ELO_BASE)), won) for opponent, won in met]


def _apply(db: Session, winner: Player, loser: Player, user_id: Optional[int] = None) -> tuple:
    """Bring a ladder up to date with a pick just saved. Returns both rows and how far each moved.

    Only these two are refitted, each against everyone he has ever met; the
    players around them settle at the next full `replay`.
    """
    if user_id is None:
        won, lost = _get_global(db, winner), _get_global(db, loser)
    else:
        won, lost = _get_user(db, user_id, winner), _get_user(db, user_id, loser)

    # Together, not each against where the other stood: the same pick explains
    # both moves, and counting it twice would throw them too far apart.
    won_games, lost_games = _games(db, winner, user_id), _games(db, loser, user_id)
    new_won, new_lost = won.rating, lost.rating
    for _ in range(10):
        new_won = fitted(new_won, [(new_lost if o == loser.id else r, w) for o, r, w in won_games])
        new_lost = fitted(new_lost, [(new_won if o == winner.id else r, w) for o, r, w in lost_games])
    moved = new_won - won.rating, new_lost - lost.rating

    won.rating, lost.rating = new_won, new_lost
    won.wins += 1
    won.votes += 1
    lost.losses += 1
    lost.votes += 1
    return won, lost, *moved


def _get_global(db: Session, player: Player) -> PlayerRating:
    rating = db.get(PlayerRating, player.id)
    if rating is None:
        rating = PlayerRating(
            player_id=player.id,
            league=player.league,
            position=player.position,
            rating=ELO_BASE,
        )
        db.add(rating)
        db.flush()
    return rating


def _get_user(db: Session, user_id: int, player: Player) -> UserPlayerRating:
    rating = db.get(UserPlayerRating, (user_id, player.id))
    if rating is None:
        rating = UserPlayerRating(
            user_id=user_id,
            player_id=player.id,
            league=player.league,
            position=player.position,
            rating=ELO_BASE,
        )
        db.add(rating)
        db.flush()
    return rating


def replay(db: Session, league: str, user_id: Optional[int] = None) -> int:
    """Rebuild a ladder from the picks on record. Returns how many there were.

    Needed whenever a pick is removed or reversed, and run nightly after the
    sync, since a new pick only refits the two players in it.

    Pass `user_id` to rebuild one person's ladder, or omit it for the global
    one. Caller commits.
    """
    votes = db.query(Vote.winner_id, Vote.loser_id).filter(Vote.league == league)
    ladder = db.query(PlayerRating).filter(PlayerRating.league == league)
    if user_id is not None:
        votes = votes.filter(Vote.user_id == user_id)
        ladder = db.query(UserPlayerRating).filter(
            UserPlayerRating.user_id == user_id, UserPlayerRating.league == league
        )

    picks = [(winner, loser) for winner, loser in votes]
    wins = Counter(winner for winner, _ in picks)
    losses = Counter(loser for _, loser in picks)
    rows = {row.player_id: row for row in ladder}
    ratings = fit(picks, {player_id: row.rating for player_id, row in rows.items()})

    for player in db.query(Player).filter(Player.id.in_(ratings.keys() - rows.keys())):
        rows[player.id] = _get_global(db, player) if user_id is None else _get_user(db, user_id, player)
    for player_id, row in rows.items():
        if player_id not in ratings and user_id is not None:
            db.delete(row)
            continue
        # The global ladder keeps a row for everyone, judged or not: the sync
        # seeds them and the matchup pool is an inner join onto them.
        row.rating = ratings.get(player_id, float(ELO_BASE))
        row.wins, row.losses = wins[player_id], losses[player_id]
        row.votes = row.wins + row.losses
    db.flush()
    return len(picks)


def replay_all(db: Session, league: str) -> None:
    """Rebuild the global ladder and everyone's own. Caller commits."""
    replay(db, league)
    voters = db.query(Vote.user_id).filter(Vote.league == league, Vote.user_id.isnot(None)).distinct()
    for (user_id,) in voters.all():
        replay(db, league, user_id=user_id)


def record_result(
    db: Session,
    winner: Player,
    loser: Player,
    user_id: Optional[int] = None,
) -> dict:
    """Apply one vote to the global ladder, and the user's ladder if signed in.

    The vote has to be saved (flushed) first: ratings are read off the picks on
    record. Caller commits.
    """
    g_win, g_lose, delta_w, delta_l = _apply(db, winner, loser)

    result = {
        "global": {
            "winner": {"rating": round(g_win.rating, 1), "delta": round(delta_w, 1)},
            "loser": {"rating": round(g_lose.rating, 1), "delta": round(delta_l, 1)},
        }
    }

    if user_id is not None:
        u_win, u_lose, u_delta_w, u_delta_l = _apply(db, winner, loser, user_id)
        result["personal"] = {
            "winner": {"rating": round(u_win.rating, 1), "delta": round(u_delta_w, 1)},
            "loser": {"rating": round(u_lose.rating, 1), "delta": round(u_delta_l, 1)},
        }

    return result


def snapshot(
    db: Session, winner: Player, loser: Player, user_id: Optional[int] = None
) -> dict:
    """Where these two stand right now, before anything moves them."""
    taken = {
        "global": {
            "winner": _get_global(db, winner).rating,
            "loser": _get_global(db, loser).rating,
        }
    }
    if user_id is not None:
        taken["personal"] = {
            "winner": _get_user(db, user_id, winner).rating,
            "loser": _get_user(db, user_id, loser).rating,
        }
    return taken


def movement_since(
    db: Session,
    winner: Player,
    loser: Player,
    before: dict,
    user_id: Optional[int] = None,
) -> dict:
    """What a rebuild did to these two, in the shape a vote reports back.

    A replay has no delta of its own to hand out: the answer it removed had been
    moving ratings ever since it was given, and the pick that replaced it moved
    them again. Reading both ends and subtracting is the only figure here that
    is true — it is the whole of what changed, which is what the voter watched
    happen.
    """
    now = {
        "global": {
            "winner": _get_global(db, winner).rating,
            "loser": _get_global(db, loser).rating,
        }
    }
    if user_id is not None:
        now["personal"] = {
            "winner": _get_user(db, user_id, winner).rating,
            "loser": _get_user(db, user_id, loser).rating,
        }

    return {
        scope: {
            side: {
                "rating": round(now[scope][side], 1),
                "delta": round(now[scope][side] - before[scope][side], 1),
            }
            for side in ("winner", "loser")
        }
        for scope in now
    }
