"""My repertoires: for each position where I am to move, the move I play.

A colour may have several repertoires, each with a name ("Blancs agressif", "Anti-
Sicilienne"...). Within one repertoire a position has a single move; two repertoires of
the same colour may play different moves in the same position. The first repertoire of a
colour is its default: it is created on first use, and the functions that are given a
colour instead of a repertoire use it.

Twins: the same move in the same position, in two repertoires of a colour, is one thing
to remember. A new twin starts from the training state of the existing one, and an answer
moves them together (srs.py).
"""

from dataclasses import dataclass
from datetime import datetime

import chess
from django.db import transaction
from django.utils import timezone

from games import openings
from games.chess_utils import position_key
from games.models import COLORS

from .models import Repertoire, RepertoireEntry

DEFAULT_NAMES = {"white": "Blancs", "black": "Noirs"}


class RepertoireError(ValueError):
    """Raised on a request the repertoire cannot honour."""


class RepertoireNotFound(LookupError):
    """Raised for a repertoire id that does not exist."""


def get_repertoire(color: str) -> Repertoire:
    """The default repertoire of a colour (its first one), created on first use."""
    if color not in COLORS:
        raise RepertoireError(f"Couleur inconnue : {color}")
    rep = Repertoire.objects.filter(color=color).order_by("position", "id").first()
    if rep is None:
        rep = Repertoire.objects.create(color=color, name=DEFAULT_NAMES[color])
    return rep


def resolve(target: "Repertoire | str") -> Repertoire:
    """A repertoire given as itself, or as a colour (its default repertoire)."""
    return target if isinstance(target, Repertoire) else get_repertoire(target)


def repertoire_by_id(repertoire_id: int) -> Repertoire:
    rep = Repertoire.objects.filter(pk=repertoire_id).first()
    if rep is None:
        raise RepertoireNotFound("Répertoire introuvable.")
    return rep


def repertoires(color: str | None = None) -> list[Repertoire]:
    """My repertoires, white first, each colour in its order; every colour has one."""
    for c in COLORS:
        if color in (None, c):
            get_repertoire(c)
    reps = Repertoire.objects.order_by("-color", "position", "id")
    return list(reps.filter(color=color) if color else reps)


def _clean_name(name: str) -> str:
    name = " ".join((name or "").split())
    if not name:
        raise RepertoireError("Donne un nom au répertoire.")
    if len(name) > 100:
        raise RepertoireError("Nom trop long (100 caractères au plus).")
    return name


def _check_unique(color: str, name: str, exclude: int | None = None) -> None:
    same = Repertoire.objects.filter(color=color, name__iexact=name).exclude(pk=exclude)
    if same.exists():
        raise RepertoireError(f"Un répertoire « {name} » existe déjà pour cette couleur.")


def create_repertoire(name: str, color: str) -> Repertoire:
    if color not in COLORS:
        raise RepertoireError(f"Couleur inconnue : {color}")
    get_repertoire(color)  # the default comes first
    name = _clean_name(name)
    _check_unique(color, name)
    last = Repertoire.objects.filter(color=color).order_by("-position").first()
    return Repertoire.objects.create(
        name=name, color=color, position=(last.position + 1) if last else 0
    )


def rename_repertoire(rep: Repertoire, name: str) -> Repertoire:
    name = _clean_name(name)
    _check_unique(rep.color, name, exclude=rep.pk)
    rep.name = name
    rep.save(update_fields=["name"])
    return rep


def delete_repertoire(rep: Repertoire) -> int:
    """Deletes a repertoire and its moves; returns how many moves went with it."""
    if Repertoire.objects.filter(color=rep.color).count() <= 1:
        raise RepertoireError(
            "C'est le seul répertoire de cette couleur : il ne peut pas être supprimé."
        )
    count = rep.entries.count()
    rep.delete()
    return count


def entries_by_key(rep: Repertoire) -> dict[str, RepertoireEntry]:
    return {e.position_key: e for e in RepertoireEntry.objects.filter(repertoire=rep)}


def moves_by_key(target: "Repertoire | str") -> dict[str, str]:
    """position key -> SAN of my move, in one repertoire."""
    rep = resolve(target)
    return {key: entry.move_san for key, entry in entries_by_key(rep).items()}


@dataclass(frozen=True)
class Choice:
    """My move in one position in one repertoire, and since when it is my move there."""

    san: str
    uci: str
    chosen_at: datetime
    srs_level: int
    repertoire_id: int = 0
    repertoire_name: str = ""


def choices_by_key(color: str) -> dict[str, list[Choice]]:
    """position key -> my moves there, one per repertoire of the colour that has one."""
    out: dict[str, list[Choice]] = {}
    for rep in repertoires(color):
        for key, e in entries_by_key(rep).items():
            out.setdefault(key, []).append(
                Choice(e.move_san, e.move_uci, e.chosen_at, e.srs_level, rep.id, rep.name)
            )
    return out


def reached_keys(rep: Repertoire) -> set[str]:
    """Positions where I am to move that the lines of a repertoire lead to, with or
    without a move of mine there: following my moves and every reply of the opponent."""
    entries = entries_by_key(rep)
    me = chess.WHITE if rep.color == "white" else chess.BLACK
    reached: set[str] = set()
    stack = [chess.Board()]
    while stack:
        board = stack.pop()
        if board.turn == me:
            key = position_key(board)
            if key in reached:
                continue
            reached.add(key)
            entry = entries.get(key)
            if entry is None:
                continue
            board.push(chess.Move.from_uci(entry.move_uci))
            stack.append(board)
        else:
            for move in board.legal_moves:
                after = board.copy(stack=False)
                after.push(move)
                stack.append(after)
    return reached


def parse_move(board: chess.Board, move: str) -> chess.Move:
    """Accept SAN ("Nf3") or UCI ("g1f3")."""
    try:
        return board.parse_san(move)
    except ValueError:
        pass
    try:
        parsed = chess.Move.from_uci(move)
    except ValueError as exc:
        raise RepertoireError(f"Coup illisible : {move}") from exc
    if parsed not in board.legal_moves:
        raise RepertoireError(f"Coup illégal : {move}")
    return parsed


SRS_FIELDS = ("srs_level", "due_at", "last_reviewed_at", "reviews", "lapses")


def twin_of(rep: Repertoire, key: str, uci: str) -> RepertoireEntry | None:
    """The same move in the same position, in another repertoire of the colour."""
    return (
        RepertoireEntry.objects.filter(repertoire__color=rep.color, position_key=key, move_uci=uci)
        .exclude(repertoire=rep)
        .order_by("-reviews", "id")
        .first()
    )


def twins(entry: RepertoireEntry) -> list[RepertoireEntry]:
    """The entry and the same move in the same position in my other repertoires."""
    return list(
        RepertoireEntry.objects.filter(
            repertoire__color=entry.repertoire.color,
            position_key=entry.position_key,
            move_uci=entry.move_uci,
        ).select_related("repertoire")
    )


def _learnt_as(entry: RepertoireEntry) -> None:
    """Gives an entry the training state of its twin, or a fresh one without twin."""
    twin = twin_of(entry.repertoire, entry.position_key, entry.move_uci)
    for name in SRS_FIELDS:
        setattr(
            entry,
            name,
            getattr(twin, name) if twin else RepertoireEntry._meta.get_field(name).get_default(),
        )


def create_entry(
    rep: Repertoire,
    board: chess.Board,
    line: list[str],
    move: chess.Move,
    comment: str = "",
    source: str = "manual",
) -> RepertoireEntry:
    entry = RepertoireEntry(
        repertoire=rep,
        position_key=position_key(board),
        fen=board.fen(),
        line_san=" ".join(line),
        move_san=board.san(move),
        move_uci=move.uci(),
        comment=comment or "",
        source=source[:20],
    )
    _learnt_as(entry)
    entry.save()
    return entry


def upsert_entry(
    target: "Repertoire | str",
    board: chess.Board,
    line: list[str],
    move: str,
    comment: str | None = None,
    source: str = "manual",
    overwrite: bool = True,
) -> tuple[RepertoireEntry, bool]:
    """Set the move I play in a position. Returns (entry, changed).

    Changing the move of an existing entry resets what was memorised: it is a new thing
    to learn (unless a twin already knows it).
    """
    rep = resolve(target)
    to_move = "white" if board.turn == chess.WHITE else "black"
    if to_move != rep.color:
        raise RepertoireError(
            "Dans cette position c'est à l'adversaire de jouer : "
            "le répertoire ne contient que mes propres coups."
        )
    parsed = parse_move(board, move)
    san, uci = board.san(parsed), parsed.uci()
    key = position_key(board)
    entry = RepertoireEntry.objects.filter(repertoire=rep, position_key=key).first()
    if entry is None:
        return create_entry(rep, board, line, parsed, comment or "", source), True
    changed = False
    if entry.move_uci != uci:
        if not overwrite:
            return entry, False
        entry.move_san, entry.move_uci = san, uci
        entry.chosen_at = timezone.now()
        entry.source = source[:20]
        _learnt_as(entry)
        changed = True
    if comment is not None and comment != entry.comment:
        entry.comment = comment
        changed = True
    if line and not entry.line_san:
        entry.line_san = " ".join(line)
    entry.save()
    return entry, changed


def fill_line(target: "Repertoire | str", line: list[str], source: str = "fill") -> dict:
    """Puts my earlier moves of a line into the repertoire, where it has none yet.

    `line` leads to the position of a move just chosen. A position where the repertoire
    already holds another move is left alone and reported: from my repertoire, the line
    is then never reached.
    """
    rep = resolve(target)
    existing = entries_by_key(rep)
    me = chess.WHITE if rep.color == "white" else chess.BLACK
    board = chess.Board()
    added: list[dict] = []
    conflicts: list[dict] = []
    for ply, san in enumerate(line):
        if board.turn == me:
            key = position_key(board)
            entry = existing.get(key)
            move = board.parse_san(san)
            if entry is None:
                create_entry(rep, board, line[:ply], move, source=source)
                added.append({"ply": ply, "san": board.san(move)})
            elif entry.move_uci != move.uci():
                conflicts.append(
                    {"ply": ply, "san": board.san(move), "repertoire_move": entry.move_san}
                )
        board.push_san(san)
    return {"added": added, "conflicts": conflicts}


def delete_entry(entry_id: int) -> bool:
    deleted, _ = RepertoireEntry.objects.filter(pk=entry_id).delete()
    return deleted > 0


def entry_dict(entry: RepertoireEntry, with_opening: bool = False) -> dict:
    data = {
        "id": entry.id,
        "key": entry.position_key,
        "fen": entry.fen,
        "line": entry.line_san.split() if entry.line_san else [],
        "move_san": entry.move_san,
        "move_uci": entry.move_uci,
        "comment": entry.comment or None,
        "source": entry.source,
        "srs_level": entry.srs_level,
        "due_at": entry.due_at.isoformat() if entry.due_at else None,
        "last_reviewed_at": (
            entry.last_reviewed_at.isoformat() if entry.last_reviewed_at else None
        ),
        "reviews": entry.reviews,
        "lapses": entry.lapses,
    }
    if with_opening:
        opening = openings.classify_line(data["line"] + [entry.move_san])
        data["opening"] = opening.name if opening else None
    return data


def list_entries(target: "Repertoire | str") -> list[dict]:
    """Every entry of a repertoire, in reading order (shallow lines first)."""
    rep = resolve(target)
    entries = sorted(
        entries_by_key(rep).values(), key=lambda e: (len(e.line_san.split()), e.line_san)
    )
    return [entry_dict(e, with_opening=True) for e in entries]


def is_due(entry: RepertoireEntry, now) -> bool:
    return entry.due_at is None or entry.due_at <= now


def summary(target: "Repertoire | str") -> dict:
    """Size and training state of a repertoire."""
    rep = resolve(target)
    entries = list(entries_by_key(rep).values())
    now = timezone.now()
    levels: dict[int, int] = {}
    for entry in entries:
        levels[entry.srs_level] = levels.get(entry.srs_level, 0) + 1
    return {
        "id": rep.id,
        "color": rep.color,
        "name": rep.name,
        "position": rep.position,
        "entries": len(entries),
        "new": sum(1 for e in entries if e.reviews == 0),
        "due": sum(1 for e in entries if e.reviews > 0 and is_due(e, now)),
        "levels": {str(level): count for level, count in sorted(levels.items())},
    }


def branch_entries(rep: Repertoire, board: chess.Board) -> list[RepertoireEntry]:
    """My moves of `rep` from a position on: its move there when I am to move, then every
    position reached by my moves and by the opponent's replies I have a move after."""
    entries = entries_by_key(rep)
    me = chess.WHITE if rep.color == "white" else chess.BLACK
    found: list[RepertoireEntry] = []
    seen: set[str] = set()
    stack = [board.copy(stack=False)]
    while stack:
        current = stack.pop()
        key = position_key(current)
        if key in seen:
            continue
        seen.add(key)
        if current.turn == me:
            entry = entries.get(key)
            if entry is None:
                continue
            found.append(entry)
            after = current.copy(stack=False)
            after.push(chess.Move.from_uci(entry.move_uci))
            stack.append(after)
        else:
            for move in current.legal_moves:
                after = current.copy(stack=False)
                after.push(move)
                if position_key(after) in entries:
                    stack.append(after)
    return found


@transaction.atomic
def move_branch(
    source: Repertoire, board: chess.Board, line: list[str], target: Repertoire, copy: bool
) -> dict:
    """Moves (or copies) the branch of `source` starting at a position into `target`.

    A position where `target` already plays another move is left in `source` and reported.
    The same move already in `target` is merged (the note is kept when `target` has none).
    My earlier moves of `line` are filled in `target`, so that the branch is reached there.
    """
    if target.pk == source.pk:
        raise RepertoireError("Choisis un autre répertoire que celui d'origine.")
    if target.color != source.color:
        raise RepertoireError("Les deux répertoires doivent être de la même couleur.")
    entries = branch_entries(source, board)
    if not entries:
        raise RepertoireError("Ce répertoire n'a aucun coup à partir de cette position.")
    existing = entries_by_key(target)
    moved = merged = 0
    conflicts: list[dict] = []
    for entry in entries:
        there = existing.get(entry.position_key)
        if there is None:
            if copy:
                clone = RepertoireEntry.objects.get(pk=entry.pk)
                clone.pk = None
                clone.repertoire = target
                clone.save()
            else:
                entry.repertoire = target
                entry.save(update_fields=["repertoire"])
            moved += 1
        elif there.move_uci == entry.move_uci:
            if entry.comment and not there.comment:
                there.comment = entry.comment
                there.save(update_fields=["comment"])
            if not copy:
                entry.delete()
            merged += 1
        else:
            line_san = entry.line_san.split() if entry.line_san else []
            conflicts.append(
                {
                    "line": line_san,
                    "ply": len(line_san),
                    "san": entry.move_san,
                    "repertoire_move": there.move_san,
                }
            )
    filled = fill_line(target, line)
    return {"moved": moved, "merged": merged, "conflicts": conflicts, "filled": filled}
