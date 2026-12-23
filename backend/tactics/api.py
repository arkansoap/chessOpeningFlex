"""The scan of my games for missed tactics, and its results."""

from typing import Literal

import chess
from django.conf import settings
from django.db.models import Exists, OuterRef
from django.http import HttpRequest
from ninja import Query, Router
from ninja.errors import HttpError

from analysis.engine import engine_service
from jobs import services as jobs

from . import scan, training
from .models import MissedTactic, Puzzle
from .schemas import AttemptIn

router = Router()

TIME_CLASSES = ("blitz", "rapid", "classical", "daily")


@router.get("/status", summary="How much of my games is scanned for tactics")
def tactics_status(request: HttpRequest):
    eligible = scan.eligible_games().count()
    pending = scan.pending_games().count()
    return {
        "engine_available": engine_service.available,
        "depth": settings.TACTICS_DEPTH,
        "eligible": eligible,
        "scanned": eligible - pending,
        "pending": pending,
        "missed": MissedTactic.objects.count(),
        "to_verify": scan.pending_candidates().count(),
        "puzzles": Puzzle.objects.filter(valid=True).count(),
        "job": jobs.get(scan.KIND),
    }


@router.post("/scan", summary="Start the scan of my games")
def start_scan(request: HttpRequest):
    if not engine_service.available:
        raise HttpError(
            503, "Stockfish n'est pas installé sur le serveur (voir le README, section Moteur)."
        )
    state, _started = scan.start_scan()
    return state


@router.post("/scan/stop", summary="Ask the scan to stop")
def stop_scan(request: HttpRequest):
    return jobs.request_stop(scan.KIND)


@router.get("/missed", summary="The tactics I missed in my games")
def missed_tactics(
    request: HttpRequest,
    color: Literal["white", "black"] | None = None,
    time_class: Literal["blitz", "rapid", "classical", "daily"] | None = None,
    sort: Literal["cost", "recent"] = "cost",
    exercise: bool | None = None,
    limit: int = Query(30, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """`cost` first puts the moves that gave away the most, `recent` the latest games.
    `exercise`: only the ones that became an exercise (true), or not (false)."""
    rows = MissedTactic.objects.select_related("game")
    if exercise is not None:
        made = Puzzle.objects.filter(game=OuterRef("game"), ply=OuterRef("ply"), valid=True)
        rows = rows.filter(Exists(made)) if exercise else rows.exclude(Exists(made))
    if color:
        rows = rows.filter(game__my_color=color)
    if time_class:
        rows = rows.filter(game__time_class=time_class)
    order = (
        ("-cost", "-game__played_at") if sort == "cost" else ("-game__played_at", "-game_id", "ply")
    )
    page = list(rows.order_by(*order)[offset : offset + limit])
    puzzles = {
        (p.game_id, p.ply): p
        for p in Puzzle.objects.filter(game_id__in={row.game_id for row in page})
    }
    return {
        "total": rows.count(),
        "items": [missed_dict(row, puzzles.get((row.game_id, row.ply))) for row in page],
    }


@router.get("/puzzles/next", summary="The next exercise to do")
def next_puzzle(
    request: HttpRequest,
    theme: str | None = None,
    time_class: Literal["blitz", "rapid", "classical", "daily"] | None = None,
    mode: Literal["due", "new", "all"] = "due",
    exclude: int | None = None,
):
    """`theme`: one of the themes, or `other` for the exercises with none.
    `mode`: `due` (the reviews that are due, then the new ones), `new`, `all`."""
    if theme and theme not in training.THEME_FILTERS:
        raise HttpError(422, f"Thème inconnu : {theme}.")
    return training.next_puzzle(theme or None, time_class, mode, exclude)


@router.post("/puzzles/{puzzle_id}/attempt", summary="Record a go at an exercise")
def attempt_puzzle(request: HttpRequest, puzzle_id: int, payload: AttemptIn):
    result = training.record(puzzle_id, payload.success, payload.slower)
    if result is None:
        raise HttpError(404, "Exercice introuvable.")
    return result


def puzzle_dict(puzzle: Puzzle) -> dict:
    board = chess.Board(puzzle.fen)
    moves = [chess.Move.from_uci(m) for m in puzzle.moves_uci.split()]
    return {
        "id": puzzle.id,
        "valid": puzzle.valid,
        "reason": puzzle.reason,
        "themes": puzzle.themes,
        "moves_uci": [m.uci() for m in moves],
        "solution_san": board.variation_san(moves) if moves else "",
    }


def missed_dict(row: MissedTactic, puzzle: Puzzle | None = None) -> dict:
    game = row.game
    return {
        "id": row.id,
        "ply": row.ply,
        "move_number": row.ply // 2 + 1,
        "fen": row.fen,
        "my_color": game.my_color,
        "played_san": row.played_san,
        "played_uci": row.played_uci,
        "best_san": row.best_san,
        "best_uci": row.best_uci,
        "pv_san": row.pv_san,
        "best": {"cp": row.best_cp, "mate": row.best_mate},
        "played": {"cp": row.played_cp, "mate": row.played_mate},
        "cost": row.cost,
        # Not checked yet: null.
        "puzzle": puzzle_dict(puzzle) if puzzle else None,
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
