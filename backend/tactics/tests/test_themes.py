"""The themes read on the solution of an exercise."""

from tactics.themes import themes

SCHOLAR = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"


def test_mate_in_one():
    assert themes(SCHOLAR, ["h5f7"]) == ["mate_in_1"]


def test_knight_fork_of_king_and_rook():
    fen = "r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1"
    assert themes(fen, ["d5c7", "e8d7", "c7a8"]) == ["fork"]
    # Without winning the rook afterwards, no fork.
    assert themes(fen, ["d5c7"]) == []


def test_fork_with_black():
    fen = "4k3/8/8/8/3n4/8/8/R3K3 b - - 0 1"
    assert themes(fen, ["d4c2", "e1d2", "c2a1"]) == ["fork"]


def test_pinned_knight_attacked_by_a_pawn():
    assert themes("4k3/8/4n3/8/3P4/8/8/4R1K1 w - - 0 1", ["d4d5"]) == ["pin"]


def test_skewer_of_king_and_queen():
    fen = "4q3/8/8/4k3/8/8/8/R5K1 w - - 0 1"
    assert themes(fen, ["a1e1", "e5d6", "e1e8"]) == ["skewer"]


def test_discovered_check():
    assert themes("4k3/8/8/8/4N3/8/8/4R1K1 w - - 0 1", ["e4c5"]) == ["discovered_attack"]


def test_hanging_piece():
    assert themes("4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1", ["d1d5"]) == ["hanging_piece"]
    # A defended piece is not hanging.
    assert themes("4k3/8/4p3/3q4/8/8/8/3RK3 w - - 0 1", ["d1d5"]) == []


def test_promotion():
    assert themes("8/4P3/8/8/8/8/k7/4K3 w - - 0 1", ["e7e8q"]) == ["promotion"]


def test_a_quiet_move_has_no_theme():
    assert themes("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", ["a1a7"]) == []
