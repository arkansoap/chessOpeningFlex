"""Drafting a repertoire from what I already play.

Starting from the initial position, the draft follows my games: where I am to move it
takes my usual move, provided I play it most of the time and the engine does not object;
then it continues through every reply opponents have actually played against me often
enough.
"""

from dataclasses import replace

import chess

from analysis.leaks import load_evals, move_loss
from games.chess_utils import START_KEY, board_from_key, position_key
from games.tree import GameFilters, load_graph

from .models import Repertoire
from .services import entries_by_key, resolve, upsert_entry


def propose(
    filters: GameFilters,
    target: "Repertoire | str | None" = None,
    min_games: int = 3,
    min_share: float = 0.5,
    max_loss: float = 5.0,
    require_eval: bool = False,
) -> dict:
    """Moves that could be added, and the positions left aside with the reason.

    `min_share` is the share of my games in which I played the move; `max_loss` the drop
    in expected score tolerated (points out of 100).
    """
    rep = resolve(target if target is not None else filters.color)
    color = rep.color
    graph = load_graph(replace(filters, color=color))
    evals = load_evals()
    entries = entries_by_key(rep)
    additions: list[dict] = []
    skipped: list[dict] = []
    seen: set[str] = set()

    def after(key: str, uci: str) -> str:
        board = board_from_key(key)
        board.push(chess.Move.from_uci(uci))
        return position_key(board)

    def visit(key: str, line: list[str]) -> None:
        if key in seen:
            return
        seen.add(key)
        if not graph.is_my_turn(key):
            for edge in graph.moves(key):
                if edge.games >= min_games:
                    visit(edge.key_after, line + [edge.san])
            return

        entry = entries.get(key)
        if entry is not None:
            visit(after(key, entry.move_uci), line + [entry.move_san])
            return

        moves = graph.moves(key)
        total = sum(e.games for e in moves)
        if total < min_games:
            return
        top = moves[0]
        share = top.games / total
        base = {"key": key, "line": line, "games": total, "san": top.san, "share": round(share, 2)}
        if share < min_share:
            skipped.append(
                {**base, "reason": "hesitation", "alternatives": [e.san for e in moves[:3]]}
            )
            return
        cost = move_loss(evals.get(key), evals.get(top.key_after))
        if cost is None and require_eval:
            skipped.append({**base, "reason": "not_analysed"})
            return
        if cost is not None and cost["loss"] > max_loss:
            best = evals[key]
            skipped.append(
                {**base, "reason": "leak", "loss": cost["loss"], "best_san": best.best_san or None}
            )
            return
        additions.append({**base, "uci": top.uci, "loss": cost["loss"] if cost else None})
        visit(top.key_after, line + [top.san])

    visit(START_KEY, [])
    return {"color": color, "repertoire_id": rep.id, "additions": additions, "skipped": skipped}


def apply(filters: GameFilters, target: "Repertoire | str | None" = None, **params) -> dict:
    """Add the proposed moves to the repertoire."""
    rep = resolve(target if target is not None else filters.color)
    proposal = propose(filters, rep, **params)
    added = 0
    for item in proposal["additions"]:
        board = board_from_key(item["key"])
        _, changed = upsert_entry(
            rep, board, item["line"], item["uci"], source="adopted", overwrite=False
        )
        added += int(changed)
    return {**proposal, "added": added}
