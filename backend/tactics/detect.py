"""Missed tactics: moments where a clearly winning move was on the board and I played
another one.

Works on the evaluations of a scanned game alone, so that the thresholds can be tuned
and the list rebuilt without running the engine again.
"""

from dataclasses import dataclass

import chess

from games.chess_utils import win_percent

MATE = 10_000
# The winning move is worth at least two pawns to me...
MIN_GAIN = 200
# ... and my move gave away at least two pawns of it.
MIN_LOSS = 200
# After my move I was still clearly winning, or I already was before the opponent's
# move: nothing tactical was missed, it is the conversion of a won game.
ALREADY_WON = 300
# The chance is new: the opponent's last move gave me at least that much. Otherwise the
# winning move only kept what I already had, and missing it is a blunder of mine.
MIN_SWING = 150
# A mate in that many moves or fewer always counts, however the game stood.
SURE_MATE = 3


def value(cp: int | None, mate: int | None) -> int:
    """One number for an evaluation, from the side it is given for: a mate is worth
    more than any material, a shorter one more than a longer one."""
    if mate is not None:
        if mate > 0:
            return MATE - 10 * mate
        return -MATE - 10 * mate  # mate 0: already mated, the worst
    return cp or 0


@dataclass
class Missed:
    ply: int
    fen: str
    played_san: str
    played_uci: str
    best_san: str
    best_uci: str
    pv_san: str
    best_cp: int | None
    best_mate: int | None
    played_cp: int | None
    played_mate: int | None
    cost: float


def find_missed(moves_san: list[str], my_color: str, evals: list[list]) -> list[Missed]:
    """The tactics I missed in a game, given the evaluation of each of its positions."""
    me = chess.WHITE if my_color == "white" else chess.BLACK
    board = chess.Board()
    found: list[Missed] = []
    for ply, san in enumerate(moves_san):
        if ply + 1 >= len(evals):
            break
        try:
            move = board.parse_san(san)
        except ValueError:
            break
        if board.turn == me:
            missed = check_move(board, ply, move, evals)
            if missed is not None:
                found.append(missed)
        board.push(move)
    return found


def check_move(board: chess.Board, ply: int, move: chess.Move, evals: list[list]) -> Missed | None:
    """`board` is the position before my move `move`, number `ply` of the game."""
    cp, mate, best_uci, pv_uci = evals[ply]
    if not best_uci or best_uci == move.uci():
        return None
    best = value(cp, mate)
    after_cp, after_mate = evals[ply + 1][0], evals[ply + 1][1]
    played = -value(after_cp, after_mate)
    if played >= MATE - 1000:
        return None  # my move mates as well
    sure_mate = mate is not None and 0 < mate <= SURE_MATE
    if not sure_mate:
        if best < MIN_GAIN or best - played < MIN_LOSS or played >= ALREADY_WON:
            return None
        if ply >= 1:
            before = -value(evals[ply - 1][0], evals[ply - 1][1])
            if before >= ALREADY_WON or best - before < MIN_SWING:
                return None

    best_move = chess.Move.from_uci(best_uci)
    line = [chess.Move.from_uci(m) for m in pv_uci.split()] or [best_move]
    if line[0] != best_move:
        line = [best_move]
    try:
        pv_san = board.variation_san(line)
    except (ValueError, AssertionError):
        pv_san = board.variation_san([best_move])
    return Missed(
        ply=ply,
        fen=board.fen(),
        played_san=board.san(move),
        played_uci=move.uci(),
        best_san=board.san(best_move),
        best_uci=best_uci,
        pv_san=pv_san,
        best_cp=cp,
        best_mate=mate,
        played_cp=None if after_cp is None else -after_cp,
        played_mate=None if after_mate is None else -after_mate,
        cost=round(win_percent(cp, mate) - (100 - win_percent(after_cp, after_mate)), 1),
    )
