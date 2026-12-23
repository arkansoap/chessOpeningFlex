"""The scan of my games for missed tactics, and its results."""

from typing import Literal

from django.conf import settings
from django.http import HttpRequest
from ninja import Query, Router
from ninja.errors import HttpError

from analysis.engine import engine_service
from jobs import services as jobs

from . import scan
from .models import MissedTactic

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
    limit: int = Query(30, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """`cost` first puts the moves that gave away the most, `recent` the latest games."""
    rows = MissedTactic.objects.select_related("game")
    if color:
        rows = rows.filter(game__my_color=color)
    if time_class:
        rows = rows.filter(game__time_class=time_class)
    order = (
        ("-cost", "-game__played_at") if sort == "cost" else ("-game__played_at", "-game_id", "ply")
    )
    return {
        "total": rows.count(),
        "items": [missed_dict(row) for row in rows.order_by(*order)[offset : offset + limit]],
    }


def missed_dict(row: MissedTactic) -> dict:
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
