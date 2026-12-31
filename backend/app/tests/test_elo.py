import itertools
import random
import uuid

import pytest

from database.models import Matchup, PlayerRating, UserPlayerRating, Vote
from services import elo


def _pick(db, winner, loser, user_id=None):
    """Save a pick, then rate it, as the vote endpoint does."""
    matchup = Matchup(id=uuid.uuid4().hex, league=winner.league, player_a_id=winner.id, player_b_id=loser.id)
    db.add(matchup)
    db.flush()
    db.add(Vote(matchup_id=matchup.id, league=winner.league, winner_id=winner.id, loser_id=loser.id, user_id=user_id))
    db.flush()
    result = elo.record_result(db, winner, loser, user_id=user_id)
    db.commit()
    return result


def _global(db, player):
    return db.get(PlayerRating, player.id).rating


def test_even_matchup_moves_both_by_the_same_amount(db, pool):
    result = _pick(db, pool[0], pool[1])

    assert result["global"]["winner"]["delta"] == -result["global"]["loser"]["delta"] > 0
    assert _global(db, pool[0]) + _global(db, pool[1]) == pytest.approx(3000, abs=0.1)


def test_a_surprise_moves_a_player_more_than_the_expected(db, pool):
    strong, weak = pool[0], pool[1]
    for other in pool[2:5]:
        _pick(db, strong, other)
        _pick(db, other, weak)

    expected = _pick(db, strong, weak)["global"]["winner"]["delta"]
    upset = _pick(db, weak, strong)["global"]["winner"]["delta"]
    assert 0 < expected < upset


def test_the_order_picks_were_made_in_does_not_matter():
    strength = {n: n for n in range(12)}
    picks = [(max(a, b, key=strength.get), min(a, b, key=strength.get)) for a, b in itertools.combinations(strength, 2)]
    shuffled = random.Random(1).sample(picks, len(picks))

    ratings = elo.fit(picks)
    assert elo.fit(shuffled) == pytest.approx(ratings, abs=0.5)
    assert sorted(ratings, key=ratings.get) == sorted(strength)


def test_being_dealt_more_often_is_not_a_reason_to_rank_higher():
    """Net wins put a player who beat a dozen nobodies over the ones who beat him."""
    picks = [("busy", f"nobody{n}") for n in range(12)]
    for better in ("star", "second"):
        picks += [(better, "busy")] + [(better, f"nobody{n}") for n in range(3)]
    ratings = elo.fit(picks)
    assert ratings["busy"] < min(ratings["star"], ratings["second"])


def test_picks_one_at_a_time_land_near_a_full_rebuild(db, make_pool):
    players = make_pool(10)
    rng = random.Random(2)
    for _ in range(60):
        a, b = sorted(rng.sample(range(10), 2))
        _pick(db, players[a], players[b]) if rng.random() < 0.9 else _pick(db, players[b], players[a])
    stepped = {p.id: _global(db, p) for p in players}
    elo.replay(db, players[0].league)
    rebuilt = {p.id: _global(db, p) for p in players}

    assert max(abs(stepped[i] - rebuilt[i]) for i in stepped) < 60
    assert db.get(PlayerRating, players[0].id).votes == sum(
        players[0].id in pair for pair in db.query(Vote.winner_id, Vote.loser_id))


def test_anonymous_vote_touches_only_the_global_ladder(db, pool):
    result = _pick(db, pool[0], pool[1])

    assert "personal" not in result
    assert db.query(UserPlayerRating).count() == 0


def test_signed_in_vote_updates_both_ladders(db, pool):
    result = _pick(db, pool[0], pool[1], user_id=7)

    assert result["personal"]["winner"]["delta"] > 0
    assert db.get(UserPlayerRating, (7, pool[0].id)).rating > 1500.0
    # One user's opinion must not be visible in anyone else's list.
    assert db.get(UserPlayerRating, (9, pool[0].id)) is None


def test_expected_score_is_symmetric():
    assert elo.expected_score(1500, 1500) == 0.5
    assert elo.expected_score(1700, 1500) + elo.expected_score(1500, 1700) == 1.0
