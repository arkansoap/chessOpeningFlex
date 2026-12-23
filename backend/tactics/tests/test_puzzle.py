"""Where an exercise starts and ends, with a scripted engine, then the real one."""

import chess
import pytest

from analysis.engine import EngineService, stockfish_path
from games.chess_utils import position_key
from tactics.puzzle import MAX_MY_MOVES, only_move, solve
from tactics.themes import themes

SCHOLAR = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
FORK = "r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1"
FORK_WITH_PAWNS = "r3k3/8/8/3N4/8/8/PPP5/4K3 w - - 0 1"


def line(uci: str, cp: int | None = None, mate: int | None = None) -> dict:
    return {"cp": cp, "mate": mate, "uci": uci, "pv_uci": uci}


class ScriptedLines:
    """Lines per position; elsewhere the first legal moves, the first one far better."""

    def __init__(self, script: dict[str, list[dict]]):
        self.script = script

    def analyse_lines(self, board: chess.Board, depth: int, multipv: int = 1) -> list[dict]:
        if board.is_game_over():
            return []
        scripted = self.script.get(position_key(board))
        if scripted is not None:
            return scripted[:multipv]
        legal = list(board.legal_moves)
        return [line(legal[0].uci(), cp=900), line(legal[-1].uci(), cp=-900)][:multipv]


def key_after(fen: str, *moves: str) -> str:
    board = chess.Board(fen)
    for move in moves:
        board.push_uci(move)
    return position_key(board)


def test_only_move():
    assert only_move([line("a", cp=300)])
    assert only_move([line("a", cp=300), line("b", cp=0)])
    assert not only_move([line("a", cp=300), line("b", cp=250)])
    # Once the game is won, two pawns more or less make no difference.
    assert not only_move([line("a", cp=900), line("b", cp=600)])
    assert only_move([line("a", mate=2), line("b", cp=900)])
    # Several mates: any move keeping a forced mate will be accepted.
    assert only_move([line("a", mate=2), line("b", mate=3)])
    assert only_move([line("a", mate=2), line("b", mate=2)])
    assert only_move([line("a", mate=1), line("b", mate=1)])


def test_a_mate_in_one():
    engine = ScriptedLines(
        {position_key(chess.Board(SCHOLAR)): [line("h5f7", mate=1), line("d2d3", cp=30)]}
    )
    solution = solve(chess.Board(SCHOLAR), engine, 16)
    assert solution.valid and solution.moves == ["h5f7"]


def test_the_exercise_ends_after_my_last_forced_move():
    engine = ScriptedLines(
        {
            position_key(chess.Board(FORK_WITH_PAWNS)): [line("d5c7", cp=500), line("d5e3", cp=0)],
            key_after(FORK_WITH_PAWNS, "d5c7"): [line("e8d7", cp=-500)],
            key_after(FORK_WITH_PAWNS, "d5c7", "e8d7"): [line("c7a8", cp=520), line("c7b5", cp=0)],
            key_after(FORK_WITH_PAWNS, "d5c7", "e8d7", "c7a8"): [line("d7c8", cp=-520)],
            # From here several moves win: the tactic has paid off.
            key_after(FORK_WITH_PAWNS, "d5c7", "e8d7", "c7a8", "d7c8"): [
                line("a8b6", cp=500),
                line("a2a3", cp=490),
            ],
        }
    )
    solution = solve(chess.Board(FORK_WITH_PAWNS), engine, 16)
    assert solution.valid and solution.moves == ["d5c7", "e8d7", "c7a8"]
    assert solution.continuation == ["d7c8", "a8b6"]
    assert themes(FORK_WITH_PAWNS, solution.moves) == ["fork"]


def test_positions_that_are_not_exercises():
    start = position_key(chess.Board(FORK))
    several = ScriptedLines({start: [line("d5c7", cp=500), line("d5e3", cp=450)]})
    assert solve(chess.Board(FORK), several, 16).reason == "plusieurs coups gagnent"
    weak = ScriptedLines({start: [line("d5c7", cp=120), line("d5e3", cp=0)]})
    assert solve(chess.Board(FORK), weak, 16).reason == "plus assez gagnant à l'analyse approfondie"
    # Every move forced, forever.
    endless = solve(chess.Board(), ScriptedLines({}), 16)
    assert endless.reason == "trop long" and not endless.valid and MAX_MY_MOVES == 8


def test_a_mate_that_could_be_given_several_ways_is_kept():
    back_rank = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
    engine = ScriptedLines(
        {
            position_key(chess.Board(back_rank)): [line("a1a7", mate=2), line("a1b1", mate=2)],
            key_after(back_rank, "a1a7"): [line("g8h8", mate=-1)],
            key_after(back_rank, "a1a7", "g8h8"): [line("a7a8", mate=1), line("a7b7", mate=2)],
        }
    )
    solution = solve(chess.Board(back_rank), engine, 16)
    assert solution.valid and solution.moves == ["a1a7", "g8h8", "a7a8"]


needs_engine = pytest.mark.skipif(stockfish_path() is None, reason="Stockfish is not installed")


@needs_engine
def test_the_real_engine_builds_the_exercises():
    engine = EngineService(threads=1, hash_mb=16)
    try:
        mate = solve(chess.Board(SCHOLAR), engine, 12)
        # With pawns: a knight alone against a king would only draw.
        fork = solve(chess.Board(FORK_WITH_PAWNS), engine, 12)
    finally:
        engine.close()
    assert mate.moves == ["h5f7"]
    assert fork.valid and fork.moves[0] == "d5c7" and fork.moves[2] == "c7a8"
    assert "fork" in themes(FORK_WITH_PAWNS, fork.moves)
