"""Turning a missed tactic into an exercise: its solution, and where it ends.

From the position where I missed the tactic, the engine plays the line out: my move,
the opponent's best defence, my move… The exercise goes on while my move is the only
good one, and ends after my last forced move: from there several moves win about as
much, the tactic has paid off and what is left is converting the advantage. A mate
ends it too. A position where several moves win from the start is not an exercise.

A forced mate is always an exercise, even when there are several ways to give it: the
solution is the engine's shortest line, and when solving, any move that keeps a forced
mate counts (a slower one is pointed out).
"""

from dataclasses import dataclass, field
from typing import Protocol

import chess

from games.chess_utils import win_percent

from .detect import MIN_GAIN, value

# My best move is the only good one when the second best leaves this many points of
# expected score less (0-100 scale): about a pawn and a half in a level position, much
# more once the game is won, where a better move no longer matters.
UNIQUE_GAP = 15.0
# More moves of mine than that: not a tactic any more.
MAX_MY_MOVES = 8
# Half-moves of the engine line kept after the end of the exercise: where the material
# is actually won, which the themes look at.
CONTINUATION = 6


class LinesEngine(Protocol):
    def analyse_lines(self, board: chess.Board, depth: int, multipv: int = 1) -> list[dict]: ...


@dataclass
class Solution:
    moves: list[str] = field(default_factory=list)
    # Why the position is not an exercise; empty when it is one.
    reason: str = ""
    # How the engine goes on after the last move of the exercise.
    continuation: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.reason and bool(self.moves)


def _value(line: dict) -> int:
    return value(line["cp"], line["mate"])


def _win(line: dict) -> float:
    return win_percent(line["cp"], line["mate"])


def _mates(line: dict) -> bool:
    return line["mate"] is not None and line["mate"] > 0


def only_move(lines: list[dict]) -> bool:
    """Whether the best of these lines is the only good move."""
    if len(lines) < 2:
        return True
    best, second = lines[0], lines[1]
    if _mates(best):
        # Other mates are no other solutions: any move keeping a forced mate counts.
        return True
    return _win(best) - _win(second) >= UNIQUE_GAP


def solve(start: chess.Board, engine: LinesEngine, depth: int) -> Solution:
    board = start.copy(stack=False)
    moves: list[str] = []
    for step in range(MAX_MY_MOVES + 1):
        lines = engine.analyse_lines(board, depth, 2)
        if not lines:
            break
        if step == 0:
            if _value(lines[0]) < MIN_GAIN:
                return Solution(reason="plus assez gagnant à l'analyse approfondie")
            if not only_move(lines):
                return Solution(reason="plusieurs coups gagnent")
        elif not only_move(lines):
            # The tactic has paid off: end on my last move, and keep the opponent's
            # reply and the engine's line from there for the themes.
            follow = [moves[-1], *lines[0]["pv_uci"].split()]
            return Solution(moves[:-1], continuation=follow[:CONTINUATION])
        if step == MAX_MY_MOVES:
            return Solution(reason="trop long")
        mine = chess.Move.from_uci(lines[0]["uci"])
        moves.append(mine.uci())
        board.push(mine)
        if board.is_game_over():
            return Solution(moves)
        replies = engine.analyse_lines(board, depth, 1)
        if not replies:
            return Solution(moves)
        reply = chess.Move.from_uci(replies[0]["uci"])
        moves.append(reply.uci())
        board.push(reply)
    if not moves:
        return Solution(reason="aucun coup à jouer")
    # Stopped after a reply: the exercise ends on my move before it.
    if len(moves) % 2 == 0:
        moves.pop()
    return Solution(moves)
