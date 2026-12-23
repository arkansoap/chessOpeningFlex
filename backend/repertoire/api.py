"""Routes for my repertoires (list, create, rename, delete; per repertoire: moves, tree,
draft, PGN, branches), for their moves and coverage of my games, and for the training
that makes them stick."""

from dataclasses import replace

from django.db import transaction
from django.http import HttpRequest, HttpResponse
from ninja import Query, Router, Status
from ninja.errors import HttpError

from games.api import pgn_text
from games.chess_utils import board_from
from games.schemas import Color, FiltersQuery

from . import adopt, coverage, pgn_io, services, srs, tree
from .models import RepertoireEntry
from .schemas import (
    AdoptIn,
    AnswerIn,
    BranchIn,
    EntryCommentIn,
    EntryIn,
    RepertoireIn,
    RepertoireRenameIn,
    TrainingColor,
    TrainingMode,
)

repertoires_router = Router()
repertoire_router = Router()
training_router = Router()

NOT_FOUND = "Coup introuvable dans le répertoire."


# --- The repertoires ----------------------------------------------------------------


@repertoires_router.get("", summary="My repertoires, white first")
def list_repertoires(request: HttpRequest, color: Color | None = None):
    return [services.summary(rep) for rep in services.repertoires(color)]


@repertoires_router.post("", summary="Create a repertoire")
def create_repertoire(request: HttpRequest, payload: RepertoireIn):
    return services.summary(services.create_repertoire(payload.name, payload.color))


@repertoires_router.get("/{repertoire_id}", summary="One repertoire with its moves")
def get_repertoire(request: HttpRequest, repertoire_id: int):
    rep = services.repertoire_by_id(repertoire_id)
    return {**services.summary(rep), "items": services.list_entries(rep)}


@repertoires_router.patch("/{repertoire_id}", summary="Rename a repertoire")
def rename_repertoire(request: HttpRequest, repertoire_id: int, payload: RepertoireRenameIn):
    rep = services.rename_repertoire(services.repertoire_by_id(repertoire_id), payload.name)
    return services.summary(rep)


@repertoires_router.delete("/{repertoire_id}", summary="Delete a repertoire and its moves")
def delete_repertoire(request: HttpRequest, repertoire_id: int):
    """`400` for the only repertoire of a colour."""
    deleted = services.delete_repertoire(services.repertoire_by_id(repertoire_id))
    return {"deleted_moves": deleted}


@repertoires_router.put("/{repertoire_id}/entry", summary="Choose the move I play in a position")
def put_entry(request: HttpRequest, repertoire_id: int, payload: EntryIn):
    """`filled` lists my earlier moves of the line added along (`fill`, on by default),
    and those left alone because the repertoire holds another move there."""
    rep = services.repertoire_by_id(repertoire_id)
    board, line = board_from(payload.line, payload.fen)
    with transaction.atomic():
        entry, _changed = services.upsert_entry(
            rep, board, line, payload.move, payload.comment, payload.source
        )
        filled = services.fill_line(rep, line) if payload.fill else {"added": [], "conflicts": []}
    return {**services.entry_dict(entry, with_opening=True), "filled": filled}


@repertoires_router.get("/{repertoire_id}/tree", summary="One repertoire as a tree of moves")
def get_tree(request: HttpRequest, repertoire_id: int, q: Query[FiltersQuery]):
    """From the starting position: my moves, the opponent's replies I have a move after
    (`covered`), and those met in my games that I have none after (`covered: false`).
    `games` counts my games through each move, with the filters. A position reached
    again by another move order is expanded once; elsewhere `transposition` is true.
    `unreached` lists my moves the tree never reaches."""
    rep = services.repertoire_by_id(repertoire_id)
    return tree.build_tree(rep, q.filters())


@repertoires_router.post("/{repertoire_id}/adopt", summary="Draft from my usual moves")
def adopt_from_games(
    request: HttpRequest, repertoire_id: int, payload: AdoptIn, q: Query[FiltersQuery]
):
    """`dry_run` only previews the draft."""
    rep = services.repertoire_by_id(repertoire_id)
    filters = replace(q.filters(), color=rep.color)
    params = payload.dict(exclude={"dry_run"})
    if payload.dry_run:
        return {**adopt.propose(filters, rep, **params), "added": 0}
    return adopt.apply(filters, rep, **params)


@repertoires_router.post("/{repertoire_id}/branch", summary="Move or copy a branch")
def move_branch(request: HttpRequest, repertoire_id: int, payload: BranchIn):
    """The moves of this repertoire from the position reached by `line` on go to `target`
    (copied with `mode: "copy"`). Positions where `target` plays another move stay and are listed
    in `conflicts`; my earlier moves of `line` are filled in `target` (`filled`)."""
    source = services.repertoire_by_id(repertoire_id)
    target = services.repertoire_by_id(payload.target)
    board, line = board_from(payload.line)
    return services.move_branch(source, board, line, target, copy=payload.mode == "copy")


@repertoires_router.get("/{repertoire_id}/export.pgn", summary="A repertoire as a PGN file")
def export_pgn(request: HttpRequest, repertoire_id: int):
    rep = services.repertoire_by_id(repertoire_id)
    slug = "".join(c if c.isalnum() else "-" for c in rep.name.lower()).strip("-") or rep.color
    return HttpResponse(
        pgn_io.export_pgn(rep),
        content_type="application/x-chess-pgn",
        headers={"Content-Disposition": f'attachment; filename="repertoire-{slug}.pgn"'},
    )


@repertoires_router.post("/{repertoire_id}/import-pgn", summary="Read my moves from a PGN file")
def import_pgn(request: HttpRequest, repertoire_id: int, overwrite: bool = False):
    rep = services.repertoire_by_id(repertoire_id)
    return pgn_io.import_pgn(rep, pgn_text(request), overwrite)


# --- Moves and coverage -------------------------------------------------------------


@repertoire_router.get("/coverage", summary="How far my repertoires carry my games")
def get_coverage(
    request: HttpRequest,
    q: Query[FiltersQuery],
    repertoire: int | None = Query(None, description="Only the games following it"),
):
    """Each game is followed with all my repertoires of its colour; it belongs to those
    that followed it the longest (`repertoire_ids` of each gap and deviation)."""
    return coverage.coverage(q.filters(), repertoire)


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


@repertoire_router.get("/{color}/review", summary="My recent games against my repertoires")
def get_review(
    request: HttpRequest,
    color: Color,
    limit: int = Query(30, ge=1, le=200),
    repertoire: int | None = Query(None, description="Only the games following it"),
):
    return coverage.review(color, limit, repertoire)


# --- Training -----------------------------------------------------------------------


@training_router.get("/next", summary="The next position to answer")
def next_question(
    request: HttpRequest,
    color: TrainingColor = "any",
    mode: TrainingMode = "due",
    exclude: int | None = Query(None, description="Entry just asked, not to repeat at once"),
    repertoire: int | None = Query(None, description="Train this repertoire only"),
):
    """The same move in the same position in several repertoires is asked once, unless
    one repertoire is trained."""
    return srs.next_question(None if color == "any" else color, mode, exclude, repertoire)


@training_router.post("/answer", summary="Check my answer and reschedule the move")
def submit_answer(request: HttpRequest, payload: AnswerIn):
    result = srs.answer(payload.entry_id, payload.move, payload.reveal, payload.strict)
    if result is None:
        raise HttpError(404, "Ce coup n'est plus dans le répertoire.")
    return result


@training_router.get("/stats", summary="Training activity and state of each repertoire")
def training_stats(request: HttpRequest, days: int = Query(30, ge=1, le=365)):
    return srs.stats(days)
