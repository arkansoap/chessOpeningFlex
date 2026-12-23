"""The exercises: the order they come in, the filters, and what an attempt changes."""

from datetime import timedelta

import pytest
from django.utils import timezone

from config.api import api
from config.testing import LoggedInClient
from games.chess_utils import board_from
from games.models import Game
from tactics import training
from tactics.models import MissedTactic, Puzzle, PuzzleAttempt

client = LoggedInClient(api)

SCHOLAR = "e4 e5 Bc4 Nc6 Qh5 Nf6"


def make_puzzle(
    name: str,
    days_ago: int = 0,
    themes: list[str] | None = None,
    time_class: str = "blitz",
    valid: bool = True,
) -> Puzzle:
    game = Game.objects.create(
        platform="lichess",
        external_id=name,
        white="me",
        black=name,
        result="1-0",
        my_color="white",
        my_result="win",
        opponent=name,
        time_class=time_class,
        played_at=timezone.now() - timedelta(days=days_ago),
        moves_san=SCHOLAR + " d3 a6",
        ply_count=8,
    )
    fen = board_from(SCHOLAR)[0].fen()
    return Puzzle.objects.create(
        game=game,
        ply=6,
        fen=fen,
        moves_uci="h5f7",
        themes=["mate_in_1"] if themes is None else themes,
        valid=valid,
        depth=16,
    )


@pytest.fixture
def puzzles(db):
    return {
        "old": make_puzzle("old", days_ago=10),
        "recent": make_puzzle("recent", days_ago=1),
        "rapid": make_puzzle("rapid", days_ago=5, themes=["fork"], time_class="rapid"),
        "plain": make_puzzle("plain", days_ago=3, themes=[]),
        "rejected": make_puzzle("rejected", valid=False),
    }


def ids(rows) -> list[str]:
    return [p.game.opponent for p in rows]


def test_new_exercises_come_from_the_most_recent_games_first(puzzles):
    assert ids(training.queue()) == ["recent", "plain", "rapid", "old"]
    assert training.counts() == {"due": 0, "new": 4, "total": 4}


def test_filters(puzzles):
    assert ids(training.queue(theme="fork")) == ["rapid"]
    assert ids(training.queue(theme="mate_in_1")) == ["recent", "old"]
    assert ids(training.queue(theme=training.OTHER)) == ["plain"]
    assert ids(training.queue(time_class="rapid")) == ["rapid"]


def test_a_solved_exercise_comes_back_in_three_days(puzzles):
    puzzle = puzzles["recent"]
    before = timezone.now()
    result = training.record(puzzle.id, success=True)
    puzzle.refresh_from_db()
    assert result["srs_level"] == puzzle.srs_level == 1
    assert timedelta(days=3) <= puzzle.due_at - before < timedelta(days=3, minutes=1)
    assert (puzzle.reviews, puzzle.lapses) == (1, 0)
    assert "recent" not in ids(training.queue())
    assert ids(training.queue(mode="new")) == ["plain", "rapid", "old"]
    # "all": the ones never done first, the last one done at the end.
    assert ids(training.queue(mode="all"))[-1] == "recent"
    training.record(puzzle.id, success=True)
    puzzle.refresh_from_db()
    assert puzzle.srs_level == 2 and puzzle.due_at - timezone.now() > timedelta(days=6)


def test_a_missed_exercise_comes_back_the_next_day_before_the_new_ones(puzzles):
    puzzle = puzzles["old"]
    training.record(puzzle.id, success=True)
    training.record(puzzle.id, success=False)
    puzzle.refresh_from_db()
    assert (puzzle.srs_level, puzzle.lapses, puzzle.reviews) == (0, 1, 2)
    assert timedelta(hours=23) < puzzle.due_at - timezone.now() <= timedelta(days=1)
    assert "old" not in ids(training.queue())
    # The next day it is due, and reviews come before new exercises.
    Puzzle.objects.filter(pk=puzzle.pk).update(due_at=timezone.now() - timedelta(minutes=1))
    assert ids(training.queue())[0] == "old"
    assert training.counts()["due"] == 1
    attempts = list(PuzzleAttempt.objects.order_by("id").values_list("success", flat=True))
    assert attempts == [True, False]


def test_a_slower_mate_is_a_success_that_is_noted(puzzles):
    training.record(puzzles["old"].id, success=True, slower=True)
    training.record(puzzles["recent"].id, success=False, slower=True)
    rows = PuzzleAttempt.objects.order_by("id")
    assert [(a.success, a.slower) for a in rows] == [(True, True), (False, False)]


def test_routes(puzzles):
    MissedTactic.objects.create(
        game=puzzles["recent"].game,
        ply=6,
        fen=puzzles["recent"].fen,
        played_san="d3",
        played_uci="d2d3",
        best_san="Qxf7#",
        best_uci="h5f7",
        best_mate=1,
        cost=90,
    )
    data = client.get("/tactics/puzzles/next").json()
    assert data["remaining"] == 4 and data["counts"] == {"due": 0, "new": 4, "total": 4}
    exercise = data["puzzle"]
    assert exercise["game"]["opponent"] == "recent"
    assert exercise["my_color"] == "white" and exercise["moves_uci"] == ["h5f7"]
    assert exercise["solution_san"] == "4. Qxf7#" and exercise["mate"] is True
    # The opponent's move that gave the chance, and the move I played instead.
    assert exercise["last_move"] == "g8f6" and exercise["played_san"] == "d3"
    assert exercise["move_number"] == 4 and exercise["is_new"] is True

    response = client.post(f"/tactics/puzzles/{exercise['id']}/attempt", json={"success": True})
    assert response.status_code == 200 and response.json()["srs_level"] == 1
    following = client.get(
        "/tactics/puzzles/next", params={"exclude": exercise["id"], "mode": "all"}
    ).json()
    assert following["puzzle"]["id"] != exercise["id"]
    assert following["puzzle"]["played_san"] is None

    fork = client.get("/tactics/puzzles/next", params={"theme": "fork"}).json()
    assert fork["puzzle"]["game"]["opponent"] == "rapid" and fork["remaining"] == 1
    assert client.get("/tactics/puzzles/next", params={"theme": "nope"}).status_code == 422
    rejected = puzzles["rejected"].id
    assert (
        client.post(f"/tactics/puzzles/{rejected}/attempt", json={"success": True}).status_code
        == 404
    )


def test_nothing_to_do(db):
    data = client.get("/tactics/puzzles/next").json()
    assert data == {"remaining": 0, "counts": {"due": 0, "new": 0, "total": 0}, "puzzle": None}
