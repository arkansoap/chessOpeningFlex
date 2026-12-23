"""Everything known about one position, assembled for the explorer screen."""

import chess

from analysis.engine import best_line, white_pov
from analysis.leaks import INACCURACY, move_loss, severity
from analysis.models import PositionEval
from games import openings
from games.chess_utils import board_from, position_key
from games.tree import GameFilters, games_through, moves_from, score
from repertoire.models import Repertoire, RepertoireEntry
from repertoire.services import branch_entries, entries_by_key, entry_dict, get_repertoire


def position_view(
    filters: GameFilters,
    line: str | None = None,
    fen: str | None = None,
    recent_games: int = 8,
    repertoire_id: int | None = None,
) -> dict:
    """`repertoire_id`: the repertoire to read (the default one of the colour when it is
    missing or of the other colour)."""
    board, sans = board_from(line, fen)
    key = position_key(board)
    color = filters.color
    my_turn = (board.turn == chess.WHITE) == (color == "white")

    edges = moves_from(key, filters)
    rep = (
        Repertoire.objects.filter(pk=repertoire_id, color=color).first() if repertoire_id else None
    )
    rep = rep or get_repertoire(color)
    entries = entries_by_key(rep)
    entry = entries.get(key) if my_turn else None

    # Positions one move away: every legal move, so that repertoire moves and covered
    # replies show up even when no game of mine went there.
    after: dict[str, tuple[str, str]] = {}
    for move in board.legal_moves:
        san = board.san(move)
        board.push(move)
        after[move.uci()] = (san, position_key(board))
        board.pop()

    wanted = {key, *(k for _, k in after.values())}
    evals = {row.key: row for row in PositionEval.objects.filter(key__in=wanted)}
    here = evals.get(key)

    rows: dict[str, dict] = {}
    for edge in edges:
        rows[edge.uci] = edge.as_dict()

    def ensure(uci: str) -> dict:
        if uci not in rows:
            san, key_after = after[uci]
            rows[uci] = {
                "san": san,
                "uci": uci,
                "key_after": key_after,
                "games": 0,
                "wins": 0,
                "draws": 0,
                "losses": 0,
                "score": 0.0,
                "last_played": None,
            }
        return rows[uci]

    if my_turn:
        if entry is not None and entry.move_uci in after:
            ensure(entry.move_uci)
        if here is not None and here.best_uci in after:
            ensure(here.best_uci)
    else:
        for uci, (_, key_after) in after.items():
            if key_after in entries:
                ensure(uci)

    moves = []
    for uci, row in rows.items():
        child = evals.get(row["key_after"])
        row["eval"] = white_pov(child)
        if my_turn:
            row["is_repertoire"] = entry is not None and entry.move_uci == uci
            row["is_best"] = here is not None and here.best_uci == uci
            cost = move_loss(here, child)
            row["loss"] = cost["loss"] if cost else None
            row["severity"] = (
                severity(cost["loss"]) if cost and cost["loss"] >= INACCURACY else None
            )
        else:
            row["covered"] = row["key_after"] in entries
            answer = entries.get(row["key_after"])
            row["answer"] = answer.move_san if answer else None
        moves.append(row)
    moves.sort(key=lambda r: (-r["games"], not r.get("is_repertoire", False), r["san"]))

    # The move that led here, when it was mine: the screen offers to make it my
    # repertoire move, which is how a move I never played gets in. When it would replace
    # another move, the screen offers to move that line to another repertoire first.
    last_move = None
    if sans and not my_turn and board.move_stack:
        played = board.pop()
        before = position_key(board)
        previous = entries.get(before)
        replaced = previous is not None and previous.move_uci != played.uci()
        last_move = {
            "san": sans[-1],
            "uci": played.uci(),
            "is_repertoire": previous is not None and previous.move_uci == played.uci(),
            "repertoire_move": previous.move_san if previous else None,
            # My moves of this repertoire from there on, the replaced one included.
            "repertoire_branch": len(branch_entries(rep, board)) if replaced else 0,
            # My move there in my other repertoires of the colour.
            "elsewhere": _elsewhere(color, before, rep),
        }
        board.push(played)

    opening = openings.classify_line(sans) if sans else openings.lookup(key)
    total = sum(e.games for e in edges)
    wins, draws, losses = (sum(getattr(e, f) for e in edges) for f in ("wins", "draws", "losses"))
    return {
        "key": key,
        "fen": board.fen(),
        "line": sans,
        "color": color,
        "turn": "white" if board.turn == chess.WHITE else "black",
        "my_turn": my_turn,
        "opening": {"eco": opening.eco, "name": opening.name} if opening else None,
        "games": total,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "score": round(score(wins, draws, losses), 1),
        "moves": moves,
        "repertoire": entry_dict(entry) if entry else None,
        "repertoire_id": rep.id,
        "repertoire_name": rep.name,
        # My move here in my other repertoires of the colour.
        "other_repertoires": _elsewhere(color, key, rep) if my_turn else [],
        "last_move": last_move,
        "eval": {**white_pov(here), **best_line(here)} if here else None,
        "recent_games": games_through(key, filters, recent_games) if total else [],
    }


def _elsewhere(color: str, key: str, rep: Repertoire) -> list[dict]:
    """My move in a position in my other repertoires of the colour."""
    return [
        {"id": e.repertoire_id, "name": e.repertoire.name, "move_san": e.move_san}
        for e in RepertoireEntry.objects.filter(repertoire__color=color, position_key=key)
        .exclude(repertoire=rep)
        .select_related("repertoire")
        .order_by("repertoire__position", "repertoire_id")
    ]
