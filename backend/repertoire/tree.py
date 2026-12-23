"""My repertoire as a tree of moves, from the starting position.

The repertoire only stores my moves. The opponent's replies in the tree are found two
ways: every legal reply leading to a position where I have a move (covered), and the
replies met in my games that lead to none (uncovered, the gaps of the tree).

A position reached by two move orders is expanded once, at its shallowest occurrence;
elsewhere it is a leaf marked as a transposition. Expanding by breadth first gives the
shallowest occurrence.
"""

from collections import deque
from dataclasses import replace

import chess

from games.chess_utils import position_key
from games.tree import GameFilters, Graph, load_graph

from .models import Repertoire, RepertoireEntry
from .services import entries_by_key, resolve

# A line deeper than this stops the tree: no opening repertoire goes that far.
MAX_PLY = 60


def _node(board: chess.Board, move: chess.Move, line: list[str], ply: int, mine: bool) -> dict:
    san = board.san(move)
    return {
        "san": san,
        "ply": ply,
        "line": [*line, san],
        "mine": mine,
        "children": [],
    }


def build_tree(target: "Repertoire | str", filters: GameFilters) -> dict:
    """The tree of one repertoire, with game counts from `filters` (of its colour).

    Returns the root's children, the number of my moves placed in the tree, and the
    entries the tree never reaches (chosen after a move order the repertoire avoids).
    """
    rep = resolve(target)
    color = rep.color
    me = chess.WHITE if color == "white" else chess.BLACK
    entries = entries_by_key(rep)
    graph: Graph = load_graph(replace(filters, color=color))

    root: dict = {"children": []}
    expanded: set[str] = set()
    placed: set[int] = set()
    # (board, line, node whose children are filled)
    queue: deque[tuple[chess.Board, list[str], dict]] = deque([(chess.Board(), [], root)])

    while queue:
        board, line, parent = queue.popleft()
        key = position_key(board)
        if key in expanded:
            parent["transposition"] = True
            continue
        expanded.add(key)
        if len(line) >= MAX_PLY:
            continue

        if board.turn == me:
            entry: RepertoireEntry | None = entries.get(key)
            if entry is None:
                continue
            move = chess.Move.from_uci(entry.move_uci)
            if move not in board.legal_moves:
                continue
            node = _node(board, move, line, len(line), mine=True)
            node.update(
                entry_id=entry.id,
                srs_level=entry.srs_level,
                comment=entry.comment or None,
                games=_games(graph, key, entry.move_uci),
            )
            placed.add(entry.id)
            parent["children"].append(node)
            after = board.copy(stack=False)
            after.push(move)
            queue.append((after, node["line"], node))
            continue

        # The opponent to move: covered replies first, the most played first.
        played = {edge.uci: edge.games for edge in graph.moves(key)}
        covered: list[tuple[chess.Move, chess.Board]] = []
        for move in board.legal_moves:
            after = board.copy(stack=False)
            after.push(move)
            if position_key(after) in entries:
                covered.append((move, after))
        covered.sort(key=lambda item: -played.get(item[0].uci(), 0))
        covered_uci = {move.uci() for move, _ in covered}
        for move, after in covered:
            node = _node(board, move, line, len(line), mine=False)
            node.update(covered=True, games=played.get(move.uci(), 0))
            parent["children"].append(node)
            queue.append((after, node["line"], node))
        # Replies from my games with no move of mine after them.
        for uci, games in sorted(played.items(), key=lambda item: -item[1]):
            if uci in covered_uci:
                continue
            move = chess.Move.from_uci(uci)
            if move not in board.legal_moves:
                continue
            node = _node(board, move, line, len(line), mine=False)
            node.update(covered=False, games=games)
            parent["children"].append(node)

    unreached = [
        {"entry_id": e.id, "line": e.line_san.split() if e.line_san else [], "move_san": e.move_san}
        for e in sorted(entries.values(), key=lambda e: (len(e.line_san.split()), e.line_san))
        if e.id not in placed
    ]
    return {
        "repertoire_id": rep.id,
        "name": rep.name,
        "color": color,
        "children": root["children"],
        "placed": len(placed),
        "unreached": unreached,
    }


def _games(graph: Graph, key: str, uci: str) -> int:
    return next((edge.games for edge in graph.moves(key) if edge.uci == uci), 0)
