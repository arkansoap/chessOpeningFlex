"""Doing the exercises: which one comes next, and what an attempt changes.

Spaced repetition like the opening training, on a ladder of its own: an exercise I solve
comes back in 3 days, then a week, two weeks, a month, three months, six months; one I
miss comes back the next day, from the bottom of the ladder. Seeing a solved exercise
again a few hours later, as the openings do, would only test my memory of it.
"""

from datetime import timedelta

import chess
from django.db import transaction
from django.db.models import Case, F, IntegerField, Q, QuerySet, Value, When
from django.utils import timezone

from .models import MissedTactic, Puzzle, PuzzleAttempt
from .themes import THEMES

INTERVALS = [
    timedelta(0),  # level 0: new, or missed last time
    timedelta(days=3),
    timedelta(days=7),
    timedelta(days=14),
    timedelta(days=30),
    timedelta(days=90),
    timedelta(days=180),
]
MAX_LEVEL = len(INTERVALS) - 1
RETRY_AFTER = timedelta(days=1)
# "due": the reviews that are due, then the new ones; "new": only those never done;
# "all": everything, least recently done first.
MODES = ("due", "new", "all")
# Exercises with none of the themes.
OTHER = "other"
THEME_FILTERS = (*THEMES, OTHER)


def exercises(theme: str | None = None, time_class: str | None = None) -> QuerySet[Puzzle]:
    rows = Puzzle.objects.filter(valid=True).select_related("game")
    if theme == OTHER:
        rows = rows.filter(themes=[])
    elif theme:
        rows = rows.filter(themes__contains=[theme])
    if time_class:
        rows = rows.filter(game__time_class=time_class)
    return rows


def queue(
    theme: str | None = None, time_class: str | None = None, mode: str = "due"
) -> QuerySet[Puzzle]:
    """The exercises to do, in order; new ones from the most recent games first."""
    rows = exercises(theme, time_class)
    if mode == "new":
        return rows.filter(reviews=0).order_by("-game__played_at", "ply", "id")
    if mode == "all":
        return rows.order_by(F("last_reviewed_at").asc(nulls_first=True), "-game__played_at", "id")
    now = timezone.now()
    return (
        rows.filter(Q(reviews=0) | Q(due_at__lte=now))
        .annotate(
            is_new=Case(
                When(reviews=0, then=Value(1)), default=Value(0), output_field=IntegerField()
            )
        )
        .order_by("is_new", "due_at", "-game__played_at", "ply", "id")
    )


def counts(theme: str | None = None, time_class: str | None = None) -> dict:
    rows = exercises(theme, time_class)
    return {
        "due": rows.filter(reviews__gt=0, due_at__lte=timezone.now()).count(),
        "new": rows.filter(reviews=0).count(),
        "total": rows.count(),
    }


def next_puzzle(
    theme: str | None = None,
    time_class: str | None = None,
    mode: str = "due",
    exclude: int | None = None,
) -> dict:
    """The next exercise, skipping `exclude` (the one just done) when there is another."""
    rows = queue(theme, time_class, mode)
    first_two = list(rows[:2])
    candidates = [p for p in first_two if p.id != exclude] or first_two
    return {
        "remaining": rows.count(),
        "counts": counts(theme, time_class),
        "puzzle": exercise_dict(candidates[0]) if candidates else None,
    }


def _last_move(moves_san: str, ply: int) -> str | None:
    """The opponent's move that led to the position, in UCI."""
    if ply == 0:
        return None
    board = chess.Board()
    last = None
    try:
        for san in moves_san.split()[:ply]:
            last = board.push_san(san)
    except ValueError:
        return None
    return last.uci() if last else None


def exercise_dict(puzzle: Puzzle) -> dict:
    game = puzzle.game
    board = chess.Board(puzzle.fen)
    moves = [chess.Move.from_uci(m) for m in puzzle.moves_uci.split()]
    solution_san = board.variation_san(moves)
    for move in moves:
        board.push(move)
    missed = MissedTactic.objects.filter(game=game, ply=puzzle.ply).first()
    return {
        "id": puzzle.id,
        "fen": puzzle.fen,
        "my_color": "white" if chess.Board(puzzle.fen).turn == chess.WHITE else "black",
        "moves_uci": [m.uci() for m in moves],
        "solution_san": solution_san,
        "themes": puzzle.themes,
        # The solution ends in mate: any move keeping a forced mate counts.
        "mate": board.is_checkmate(),
        "last_move": _last_move(game.moves_san, puzzle.ply),
        "ply": puzzle.ply,
        "move_number": puzzle.ply // 2 + 1,
        "played_san": missed.played_san if missed else None,
        "srs_level": puzzle.srs_level,
        "is_new": puzzle.reviews == 0,
        "game": {
            "id": game.id,
            "platform": game.platform,
            "url": game.url,
            "opponent": game.opponent,
            "opponent_elo": game.opponent_elo,
            "time_class": game.time_class,
            "played_at": game.played_at,
            "my_result": game.my_result,
        },
    }


@transaction.atomic
def record(puzzle_id: int, success: bool, slower: bool = False) -> dict | None:
    """An attempt at an exercise: reschedule it and keep the attempt."""
    puzzle = Puzzle.objects.select_for_update().filter(pk=puzzle_id, valid=True).first()
    if puzzle is None:
        return None
    now = timezone.now()
    if success:
        puzzle.srs_level = min(puzzle.srs_level + 1, MAX_LEVEL)
        puzzle.due_at = now + INTERVALS[puzzle.srs_level]
    else:
        puzzle.srs_level = 0
        puzzle.due_at = now + RETRY_AFTER
        puzzle.lapses += 1
    puzzle.reviews += 1
    puzzle.last_reviewed_at = now
    puzzle.save(update_fields=["srs_level", "due_at", "last_reviewed_at", "reviews", "lapses"])
    PuzzleAttempt.objects.create(
        puzzle=puzzle, attempted_at=now, success=success, slower=success and slower
    )
    return {"id": puzzle.id, "srs_level": puzzle.srs_level, "due_at": puzzle.due_at}
