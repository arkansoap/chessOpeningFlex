"""The real Stockfish binary, when one is installed (skipped otherwise)."""

import chess
import pytest

from analysis.engine import EngineService, EngineUnavailable, stockfish_path

needs_engine = pytest.mark.skipif(stockfish_path() is None, reason="Stockfish is not installed")


@needs_engine
def test_engine_finds_a_mate_and_can_be_restarted():
    service = EngineService()
    try:
        # Scholar's mate is on the board: Qxf7#.
        board = chess.Board("r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4")
        result = service.analyse(board, depth=8)
        assert (result["mate"], result["best_san"], result["best_uci"]) == (1, "Qxf7#", "h5f7")
        assert result["pv_san"].startswith("4. Qxf7#")
        service.close()
        assert service.analyse(chess.Board(), depth=6)["cp"] is not None
    finally:
        service.close()


def test_finished_games_need_no_engine():
    mated = chess.Board("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3")
    assert EngineService().analyse(mated, 10)["mate"] == 0
    stalemate = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert EngineService().analyse(stalemate, 10)["cp"] == 0


def test_missing_binary_is_reported(settings):
    settings.STOCKFISH_PATH = "/nowhere/stockfish"
    service = EngineService()
    assert service.available is False
    with pytest.raises(EngineUnavailable):
        service.analyse(chess.Board(), 5)
