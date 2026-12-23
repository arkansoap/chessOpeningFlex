"""Routes for the repertoire (entries, coverage, recent games, draft, PGN) and for the
training that makes it stick."""

from django.db import transaction
from django.http import HttpRequest, HttpResponse
from ninja import Query, Router, Status
from ninja.errors import HttpError

from games.api import pgn_text
from games.chess_utils import board_from
from games.schemas import Color, FiltersQuery

from . import adopt, coverage, pgn_io, services, srs, tree
from .models import RepertoireEntry
from .schemas import AdoptIn, AnswerIn, EntryCommentIn, EntryIn, TrainingColor, TrainingMode

repertoire_router = Router()
training_router = Router()

NOT_FOUND = "Coup introuvable dans le répertoire."


# The fixed paths come before `/{color}`: Django tries the routes in this order.


@repertoire_router.get("/coverage", summary="How far my repertoire carries my games")
def get_coverage(request: HttpRequest, q: Query[FiltersQuery]):
    return coverage.coverage(q.filters())


@repertoire_router.get("/tree", summary="My repertoire as a tree of moves")
def get_tree(request: HttpRequest, q: Query[FiltersQuery]):
    """From the starting position: my moves, the opponent's replies I have a move after
    (`covered`), and those met in my games that I have none after (`covered: false`).
    `games` counts my games through each move, with the filters. A position reached
    again by another move order is expanded once; elsewhere `transposition` is true.
    `unreached` lists my moves the tree never reaches."""
    return tree.build_tree(q.filters())


@repertoire_router.post("/adopt", summary="Draft a repertoire from my usual moves")
def adopt_from_games(request: HttpRequest, payload: AdoptIn, q: Query[FiltersQuery]):
    """`dry_run` only previews the draft."""
    params = payload.dict(exclude={"dry_run"})
    if payload.dry_run:
        return {**adopt.propose(q.filters(), **params), "added": 0}
    return adopt.apply(q.filters(), **params)


@repertoire_router.delete("/entry/{entry_id}", response={204: None}, summary="Remove a move")
def delete_entry(request: HttpRequest, entry_id: int):
    if not services.delete_entry(entry_id):
        raise HttpError(404, NOT_FOUND)
    return Status(204, None)


@repertoire_router.patch("/entry/{entry_id}", summary="Change the note of a move")
def update_comment(request: HttpRequest, entry_id: int, payload: EntryCommentIn):
    entry = RepertoireEntry.objects.filter(pk=entry_id).first()
    if entry is None:
        raise HttpError(404, NOT_FOUND)
    entry.comment = (payload.comment or "").strip()
    entry.save(update_fields=["comment"])
    return services.entry_dict(entry, with_opening=True)


@repertoire_router.get("/{color}", summary="My repertoire for one colour")
def get_repertoire(request: HttpRequest, color: Color):
    return {**services.summary(color), "items": services.list_entries(color)}


@repertoire_router.put("/{color}/entry", summary="Choose the move I play in a position")
def put_entry(request: HttpRequest, color: Color, payload: EntryIn):
    """`filled` lists my earlier moves of the line added along (`fill`, on by default),
    and those left alone because the repertoire holds another move there."""
    board, line = board_from(payload.line, payload.fen)
    with transaction.atomic():
        entry, _changed = services.upsert_entry(
            color, board, line, payload.move, payload.comment, payload.source
        )
        filled = services.fill_line(color, line) if payload.fill else {"added": [], "conflicts": []}
    return {**services.entry_dict(entry, with_opening=True), "filled": filled}


@repertoire_router.get("/{color}/review", summary="My recent games against my repertoire")
def get_review(request: HttpRequest, color: Color, limit: int = Query(30, ge=1, le=200)):
    return coverage.review(color, limit)


@repertoire_router.get("/{color}/export.pgn", summary="My repertoire as a PGN file")
def export_pgn(request: HttpRequest, color: Color):
    return HttpResponse(
        pgn_io.export_pgn(color),
        content_type="application/x-chess-pgn",
        headers={"Content-Disposition": f'attachment; filename="repertoire-{color}.pgn"'},
    )


@repertoire_router.post("/{color}/import-pgn", summary="Read my moves from a PGN file")
def import_pgn(request: HttpRequest, color: Color, overwrite: bool = False):
    return pgn_io.import_pgn(color, pgn_text(request), overwrite)


@training_router.get("/next", summary="The next position to answer")
def next_question(
    request: HttpRequest,
    color: TrainingColor = "any",
    mode: TrainingMode = "due",
    exclude: int | None = Query(None, description="Entry just asked, not to repeat at once"),
):
    return srs.next_question(None if color == "any" else color, mode, exclude)


@training_router.post("/answer", summary="Check my answer and reschedule the move")
def submit_answer(request: HttpRequest, payload: AnswerIn):
    result = srs.answer(payload.entry_id, payload.move, payload.reveal)
    if result is None:
        raise HttpError(404, "Ce coup n'est plus dans le répertoire.")
    return result


@training_router.get("/stats", summary="Training activity and state of each repertoire")
def training_stats(request: HttpRequest, days: int = Query(30, ge=1, le=365)):
    return srs.stats(days)
