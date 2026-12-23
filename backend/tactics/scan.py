"""Scan of my games, position by position, for the tactics I missed.

A long job (hours for thousands of games): it goes from the most recent game to the
oldest, and each game is saved as soon as it is scanned, so that a stop or a restart of
the server only loses the game in progress. The engine has its own process, on one core
by default, so that the app stays responsive meanwhile.
"""

import logging
from typing import Protocol

import chess
from django.conf import settings
from django.db import transaction
from django.db.models import QuerySet

from analysis.engine import EngineService, engine_service
from games.chess_utils import position_key
from games.models import Game
from jobs import services as jobs

from .detect import find_missed
from .models import GameScan, MissedTactic

logger = logging.getLogger(__name__)

KIND = "tactics"
# Too fast for a missed tactic to say much.
SKIPPED_TIME_CLASSES = ("bullet",)
# Positions kept in memory during a run: the openings come back in game after game.
CACHE_LIMIT = 200_000


class Engine(Protocol):
    def analyse(self, board: chess.Board, depth: int | None = None) -> dict: ...


def eligible_games() -> QuerySet[Game]:
    return (
        Game.objects.exclude(my_color="")
        .exclude(moves_san="")
        .exclude(time_class__in=SKIPPED_TIME_CLASSES)
    )


def pending_games() -> QuerySet[Game]:
    return eligible_games().filter(scan__isnull=True)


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


def run_scan(state: jobs.JobState, engine: Engine | None = None, depth: int | None = None) -> int:
    """Scan every game not scanned yet. Returns how many were."""
    depth = depth or settings.TACTICS_DEPTH
    ids = list(pending_games().order_by("-played_at", "-id").values_list("id", flat=True))
    total = eligible_games().count()
    state.total = total
    state.done = total - len(ids)
    own = engine is None
    if engine is None:
        engine = EngineService(threads=settings.TACTICS_THREADS, hash_mb=settings.TACTICS_HASH_MB)
    cache: dict[str, list] = {}
    scanned = 0
    try:
        for game_id in ids:
            if state.stop_requested:
                break
            game = Game.objects.filter(pk=game_id).first()
            if game is None:
                continue
            scan_game(game, engine, depth, cache)
            scanned += 1
            state.done += 1
            state.message = f"{state.done} / {total} parties"
    finally:
        if own and isinstance(engine, EngineService):
            engine.close()
    state.result["scanned"] = scanned
    state.result["missed"] = MissedTactic.objects.count()
    return scanned


def start_scan() -> tuple[dict, bool]:
    return jobs.start(KIND, lambda state: run_scan(state))


def scan_new_games() -> bool:
    """After a sync: scan the new games at once, unless a whole backlog is waiting (that
    one is started by hand, it takes hours). Returns whether a scan was started."""
    limit = settings.TACTICS_AUTO_SCAN_MAX
    if limit <= 0 or not engine_service.available:
        return False
    waiting = pending_games().count()
    if waiting == 0 or waiting > limit:
        return False
    _state, started = start_scan()
    return started
