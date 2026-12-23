"""Routes for the engine analysis: batch job over my games, leaks, single positions."""

from django.conf import settings
from django.http import HttpRequest
from ninja import Query, Router
from ninja.errors import HttpError

from games.chess_utils import board_from
from games.schemas import FiltersQuery
from jobs import services as jobs
from repertoire.services import choices_by_key

from . import leaks
from .engine import best_line, engine_service, evaluate, white_pov
from .schemas import AnalysisRunIn, EvaluateIn

router = Router()


@router.get("/analysis/status", summary="How much of my games is analysed")
def analysis_status(request: HttpRequest, min_games: int = Query(2, ge=1, le=50)):
    pending, total = leaks.pending_targets(min_games)
    return {
        "engine_available": engine_service.available,
        "depth": settings.ANALYSIS_DEPTH,
        "total": total,
        "pending": len(pending),
        "job": jobs.get("analysis"),
    }


@router.post("/analysis/run", summary="Start the batch analysis")
def run_analysis(request: HttpRequest, payload: AnalysisRunIn):
    if not engine_service.available:
        raise HttpError(
            503, "Stockfish n'est pas installé sur le serveur (voir le README, section Moteur)."
        )
    state, _started = leaks.start_analysis(payload.min_games)
    return state


@router.post("/analysis/stop", summary="Ask the batch analysis to stop")
def stop_analysis(request: HttpRequest):
    return jobs.request_stop("analysis")


@router.post("/analysis/evaluate", summary="Evaluate one position on the server")
def evaluate_position(request: HttpRequest, payload: EvaluateIn):
    """Cached. The score is given from White's side."""
    board, _ = board_from(payload.line, payload.fen)
    row = evaluate(board, payload.depth)
    return {**white_pov(row), **best_line(row)}


@router.get("/leaks", summary="My repeated moves that cost me")
def get_leaks(
    request: HttpRequest,
    q: Query[FiltersQuery],
    min_games: int = Query(2, ge=1, le=50),
    min_loss: float = Query(leaks.INACCURACY, ge=0, le=100),
    limit: int = Query(300, ge=1, le=1000),
):
    """Every leak with its status: "open", "fixed" (another move is in the repertoire)
    or "relapse" (fixed, then played again in a later game)."""
    filters = q.filters()
    found = leaks.find_leaks(filters, min_games, min_loss, choices_by_key(filters.color))
    counts = {status: 0 for status in leaks.STATUS_ORDER}
    for leak in found:
        counts[leak["status"]] += 1
    return {"total": len(found), "counts": counts, "leaks": found[:limit]}
