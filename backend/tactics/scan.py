"""Scan of my games, position by position, for the tactics I missed, and the making of
exercises out of them.

A long job (hours for thousands of games): it goes from the most recent game to the
oldest, and each game is saved as soon as it is scanned, so that a stop or a restart of
the server only loses the game in progress. Each missed tactic is then checked deeper
(tactics/puzzle.py) and becomes an exercise, or is set aside with the reason. The engine
has its own process, on one core by default, so that the app stays responsive meanwhile.
"""

import logging
from typing import Protocol

import chess
from django.conf import settings
from django.db import transaction
from django.db.models import Exists, OuterRef, QuerySet

from analysis.engine import EngineService, engine_service
from games.chess_utils import position_key
from games.models import Game
from jobs import services as jobs

from .detect import find_missed
from .models import GameScan, MissedTactic, Puzzle
from .puzzle import solve
from .themes import themes

logger = logging.getLogger(__name__)

KIND = "tactics"
# Too fast for a missed tactic to say much.
SKIPPED_TIME_CLASSES = ("bullet",)
# Positions kept in memory during a run: the openings come back in game after game.
CACHE_LIMIT = 200_000


class Engine(Protocol):
    def analyse(self, board: chess.Board, depth: int | None = None) -> dict: ...

    def analyse_lines(self, board: chess.Board, depth: int, multipv: int = 1) -> list[dict]: ...


def eligible_games() -> QuerySet[Game]:
    return (
        Game.objects.exclude(my_color="")
        .exclude(moves_san="")
        .exclude(time_class__in=SKIPPED_TIME_CLASSES)
    )


def pending_games() -> QuerySet[Game]:
    return eligible_games().filter(scan__isnull=True)


def pending_candidates() -> QuerySet[MissedTactic]:
    """Missed tactics not checked yet."""
    checked = Puzzle.objects.filter(game=OuterRef("game"), ply=OuterRef("ply"))
    return MissedTactic.objects.exclude(Exists(checked))


def make_puzzle(missed: MissedTactic, engine: Engine, depth: int) -> Puzzle:
    """Check a missed tactic deeper: an exercise, or the reason it is not one."""
    solution = solve(chess.Board(missed.fen), engine, depth)
    puzzle, _ = Puzzle.objects.update_or_create(
        game_id=missed.game_id,
        ply=missed.ply,
        defaults={
            "fen": missed.fen,
            "moves_uci": " ".join(solution.moves),
            "themes": themes(missed.fen, solution.moves, solution.continuation)
            if solution.valid
            else [],
            "valid": solution.valid,
            "reason": solution.reason,
            "depth": depth,
        },
    )
    return puzzle


def scan_game(
    game: Game, engine: Engine, depth: int, cache: dict[str, list] | None = None
) -> list[MissedTactic]:
    """Evaluate every position of a game, then save it with the tactics I missed."""
    sans = game.moves_san.split()
    board = chess.Board()
    evals: list[list] = []
    for ply in range(len(sans) + 1):
        key = position_key(board)
        row = cache.get(key) if cache is not None else None
        if row is None:
            result = engine.analyse(board, depth)
            row = [
                result["cp"],
                result["mate"],
                result["best_uci"] or "",
                result.get("pv_uci") or "",
            ]
            if cache is not None:
                if len(cache) >= CACHE_LIMIT:
                    cache.clear()
                cache[key] = row
        evals.append(row)
        if ply == len(sans):
            break
        try:
            board.push_san(sans[ply])
        except ValueError:
            break  # a damaged game: keep what was read
    return save_scan(game, evals, depth)


@transaction.atomic
def save_scan(game: Game, evals: list[list], depth: int) -> list[MissedTactic]:
    GameScan.objects.update_or_create(game=game, defaults={"depth": depth, "evals": evals})
    MissedTactic.objects.filter(game=game).delete()
    found = find_missed(game.moves_san.split(), game.my_color, evals)
    return MissedTactic.objects.bulk_create(
        MissedTactic(game=game, **missed.__dict__) for missed in found
    )


def rebuild_missed() -> int:
    """Find the missed tactics again in every scanned game, after a change of thresholds."""
    total = 0
    for scan in GameScan.objects.select_related("game").iterator(chunk_size=200):
        total += len(save_scan(scan.game, scan.evals, scan.depth))
    return total


def run_scan(
    state: jobs.JobState,
    engine: Engine | None = None,
    depth: int | None = None,
    verify_depth: int | None = None,
) -> int:
    """Check the missed tactics found earlier, then scan every game not scanned yet and
    check its missed tactics at once. Returns how many games were scanned."""
    depth = depth or settings.TACTICS_DEPTH
    verify_depth = verify_depth or settings.TACTICS_VERIFY_DEPTH
    own = engine is None
    if engine is None:
        engine = EngineService(threads=settings.TACTICS_THREADS, hash_mb=settings.TACTICS_HASH_MB)
    scanned = 0
    try:
        _check_candidates(state, engine, verify_depth)
        ids = list(pending_games().order_by("-played_at", "-id").values_list("id", flat=True))
        total = eligible_games().count()
        state.total = total
        state.done = total - len(ids)
        cache: dict[str, list] = {}
        for game_id in ids:
            if state.stop_requested:
                break
            game = Game.objects.filter(pk=game_id).first()
            if game is None:
                continue
            for missed in scan_game(game, engine, depth, cache):
                make_puzzle(missed, engine, verify_depth)
            scanned += 1
            state.done += 1
            state.message = f"{state.done} / {total} parties"
    finally:
        if own and isinstance(engine, EngineService):
            engine.close()
    state.result["scanned"] = scanned
    state.result["missed"] = MissedTactic.objects.count()
    state.result["puzzles"] = Puzzle.objects.filter(valid=True).count()
    return scanned


def _check_candidates(state: jobs.JobState, engine: Engine, depth: int) -> None:
    """The missed tactics of games scanned before exercises existed, or whose check
    was interrupted."""
    ids = list(
        pending_candidates().order_by("-game__played_at", "ply").values_list("id", flat=True)
    )
    state.total = len(ids)
    state.done = 0
    for missed_id in ids:
        if state.stop_requested:
            return
        missed = MissedTactic.objects.filter(pk=missed_id).first()
        if missed is not None:
            make_puzzle(missed, engine, depth)
        state.done += 1
        state.message = f"{state.done} / {len(ids)} occasions vérifiées"


def start_scan() -> tuple[dict, bool]:
    return jobs.start(KIND, lambda state: run_scan(state))


def scan_new_games() -> bool:
    """After a sync: scan the new games at once, unless a whole backlog is waiting (that
    one is started by hand, it takes hours). Returns whether a scan was started."""
    limit = settings.TACTICS_AUTO_SCAN_MAX
    if limit <= 0 or not engine_service.available:
        return False
    waiting = pending_games().count()
    # A backlog of missed tactics to check also waits for a run started by hand.
    if waiting == 0 or waiting > limit or pending_candidates().count() > limit:
        return False
    _state, started = start_scan()
    return started
