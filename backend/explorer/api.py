"""Routes for the tree of my games, position by position."""

from django.http import HttpRequest
from ninja import Query, Router

from games import tree
from games.chess_utils import board_from
from games.schemas import FiltersQuery

from . import lichess
from .position_view import position_view

router = Router()


@router.get("/position", summary="Everything known about one position")
def get_position(
    request: HttpRequest,
    q: Query[FiltersQuery],
    line: str | None = Query(None, description="SAN moves from the start, space-separated"),
    fen: str | None = None,
    repertoire: int | None = Query(None, description="Repertoire to read (default one if absent)"),
):
    return position_view(q.filters(), line, fen, repertoire_id=repertoire)


@router.get("/openings", summary="My results opening by opening")
def get_openings(request: HttpRequest, q: Query[FiltersQuery]):
    return tree.openings_summary(q.filters())


@router.get("/lichess", summary="What Lichess players around my level play here")
def get_lichess_stats(
    request: HttpRequest,
    line: str | None = None,
    fen: str | None = None,
    rating: int = Query(1600, ge=0, le=3500, description="My approximate rating"),
):
    if not lichess.is_configured():
        return {"available": False, "reason": "Aucun jeton Lichess configuré sur le serveur."}
    board, _ = board_from(line, fen)
    try:
        data = lichess.fetch(board.fen(), lichess.bands_around(rating))
    except lichess.ExplorerUnavailable as exc:
        return {"available": False, "reason": str(exc)}
    return {"available": True, **data}
