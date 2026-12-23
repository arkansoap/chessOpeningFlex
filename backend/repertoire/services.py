"""The repertoire: for each position where I am to move, the move I play."""

from dataclasses import dataclass
from datetime import datetime

import chess
from django.utils import timezone

from games import openings
from games.chess_utils import position_key
from games.models import COLORS

from .models import Repertoire, RepertoireEntry

DEFAULT_NAMES = {"white": "Blancs", "black": "Noirs"}


class RepertoireError(ValueError):
    """Raised on a request the repertoire cannot honour."""


def get_repertoire(color: str) -> Repertoire:
    """My repertoire for a colour, created on first use."""
    if color not in COLORS:
        raise RepertoireError(f"Couleur inconnue : {color}")
    rep, _ = Repertoire.objects.get_or_create(color=color, defaults={"name": DEFAULT_NAMES[color]})
    return rep


def entries_by_key(rep: Repertoire) -> dict[str, RepertoireEntry]:
    return {e.position_key: e for e in RepertoireEntry.objects.filter(repertoire=rep)}


def moves_by_key(color: str) -> dict[str, str]:
    """position key -> SAN of my repertoire move, for one colour."""
    rep = get_repertoire(color)
    return {key: entry.move_san for key, entry in entries_by_key(rep).items()}


@dataclass(frozen=True)
class Choice:
    """My repertoire move in one position, and since when it is my move."""

    san: str
    uci: str
    chosen_at: datetime
    srs_level: int


def choices_by_key(color: str) -> dict[str, Choice]:
    """position key -> my repertoire move with its date, for one colour."""
    rep = get_repertoire(color)
    return {
        key: Choice(e.move_san, e.move_uci, e.chosen_at, e.srs_level)
        for key, e in entries_by_key(rep).items()
    }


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


def upsert_entry(
    color: str,
    board: chess.Board,
    line: list[str],
    move: str,
    comment: str | None = None,
    source: str = "manual",
    overwrite: bool = True,
) -> tuple[RepertoireEntry, bool]:
    """Set the move I play in a position. Returns (entry, changed).

    Changing the move of an existing entry resets what was memorised: it is a new thing
    to learn.
    """
    rep = get_repertoire(color)
    to_move = "white" if board.turn == chess.WHITE else "black"
    if to_move != color:
        raise RepertoireError(
            "Dans cette position c'est à l'adversaire de jouer : "
            "le répertoire ne contient que mes propres coups."
        )
    parsed = parse_move(board, move)
    san, uci = board.san(parsed), parsed.uci()
    key = position_key(board)
    entry = RepertoireEntry.objects.filter(repertoire=rep, position_key=key).first()
    if entry is None:
        entry = RepertoireEntry.objects.create(
            repertoire=rep,
            position_key=key,
            fen=board.fen(),
            line_san=" ".join(line),
            move_san=san,
            move_uci=uci,
            comment=comment or "",
            source=source[:20],
        )
        return entry, True
    changed = False
    if entry.move_uci != uci:
        if not overwrite:
            return entry, False
        entry.move_san, entry.move_uci = san, uci
        entry.chosen_at = timezone.now()
        entry.source = source[:20]
        entry.srs_level, entry.due_at, entry.last_reviewed_at = 0, None, None
        changed = True
    if comment is not None and comment != entry.comment:
        entry.comment = comment
        changed = True
    if line and not entry.line_san:
        entry.line_san = " ".join(line)
    entry.save()
    return entry, changed


def fill_line(color: str, line: list[str], source: str = "fill") -> dict:
    """Puts my earlier moves of a line into the repertoire, where it has none yet.

    `line` leads to the position of a move just chosen. A position where the repertoire
    already holds another move is left alone and reported: from my repertoire, the line
    is then never reached.
    """
    rep = get_repertoire(color)
    existing = entries_by_key(rep)
    me = chess.WHITE if color == "white" else chess.BLACK
    board = chess.Board()
    added: list[dict] = []
    conflicts: list[dict] = []
    for ply, san in enumerate(line):
        if board.turn == me:
            key = position_key(board)
            entry = existing.get(key)
            move = board.parse_san(san)
            if entry is None:
                RepertoireEntry.objects.create(
                    repertoire=rep,
                    position_key=key,
                    fen=board.fen(),
                    line_san=" ".join(line[:ply]),
                    move_san=board.san(move),
                    move_uci=move.uci(),
                    source=source,
                )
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


def list_entries(color: str) -> list[dict]:
    """Every entry of a colour, in reading order (shallow lines first)."""
    rep = get_repertoire(color)
    entries = sorted(
        entries_by_key(rep).values(), key=lambda e: (len(e.line_san.split()), e.line_san)
    )
    return [entry_dict(e, with_opening=True) for e in entries]


def is_due(entry: RepertoireEntry, now) -> bool:
    return entry.due_at is None or entry.due_at <= now


def summary(color: str) -> dict:
    """Size and training state of a repertoire."""
    rep = get_repertoire(color)
    entries = list(entries_by_key(rep).values())
    now = timezone.now()
    levels: dict[int, int] = {}
    for entry in entries:
        levels[entry.srs_level] = levels.get(entry.srs_level, 0) + 1
    return {
        "color": color,
        "name": rep.name,
        "entries": len(entries),
        "new": sum(1 for e in entries if e.reviews == 0),
        "due": sum(1 for e in entries if e.reviews > 0 and is_due(e, now)),
        "levels": {str(level): count for level, count in sorted(levels.items())},
    }
