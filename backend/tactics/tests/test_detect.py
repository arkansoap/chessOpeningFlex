"""Finding the tactics I missed, from the evaluations of a game alone."""

from tactics.detect import find_missed, value

# 1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. ? : Qxf7# was on the board.
SCHOLAR = "e4 e5 Bc4 Nc6 Qh5 Nf6".split()


def flat(n: int) -> list[list]:
    """Evaluations of n positions, all level."""
    return [[20, None, "", ""] for _ in range(n)]


def test_value_orders_mates_and_material():
    assert value(None, 1) > value(None, 3) > value(900, None) > value(0, None)
    assert value(None, 0) < value(None, -3) < value(-900, None)
    assert value(None, None) == 0


def test_a_missed_mate_is_found():
    moves = SCHOLAR + ["d3", "a6"]
    evals = flat(len(moves) + 1)
    evals[6] = [None, 1, "h5f7", "h5f7"]
    evals[7] = [-30, None, "", ""]  # after 4.d3, Black to move: -0.3 for Black
    [missed] = find_missed(moves, "white", evals)
    assert (missed.ply, missed.played_san, missed.best_san, missed.pv_san) == (
        6,
        "d3",
        "Qxf7#",
        "4. Qxf7#",
    )
    assert (missed.best_mate, missed.played_cp) == (1, 30)
    assert missed.cost > 40
    # Playing it is not a miss.
    assert find_missed(SCHOLAR + ["Qxf7#"], "white", flat(7) + [[None, 0, "", ""]]) == []


def test_only_my_moves_count():
    moves = SCHOLAR + ["d3", "a6"]
    evals = flat(len(moves) + 1)
    evals[6] = [None, 1, "h5f7", "h5f7"]
    assert find_missed(moves, "black", evals) == []


def material_case(best: int, played: int, before: int = 0) -> list:
    """White, at move 4, could win `best` and kept `played`; `before` was the score
    before Black's third move. All from White's side."""
    moves = SCHOLAR + ["d3", "a6"]
    evals = flat(len(moves) + 1)
    evals[5] = [-before, None, "", ""]  # Black to move
    evals[6] = [best, None, "h5e5", "h5e5 f8e7"]
    evals[7] = [-played, None, "", ""]
    return find_missed(moves, "white", evals)


def test_thresholds_of_a_material_win():
    [missed] = material_case(best=350, played=20)
    assert missed.pv_san == "4. Qxe5+ Be7" and missed.best_cp == 350 and missed.played_cp == 20
    assert material_case(best=180, played=-50) == []  # not winning enough
    assert material_case(best=350, played=200) == []  # gave away less than two pawns
    assert material_case(best=700, played=350) == []  # still clearly winning
    assert material_case(best=350, played=20, before=400) == []  # already won before
    # Kept what I already had: missing it is a blunder of mine, not a missed tactic.
    assert material_case(best=350, played=20, before=250) == []


def test_a_broken_engine_line_keeps_the_first_move():
    moves = SCHOLAR + ["d3", "a6"]
    evals = flat(len(moves) + 1)
    evals[6] = [None, 1, "h5f7", "h5f7 e8e7"]  # nothing follows a mate
    assert find_missed(moves, "white", evals)[0].pv_san == "4. Qxf7#"


def test_a_long_mate_follows_the_rules_of_material():
    moves = SCHOLAR + ["d3", "a6"]
    evals = flat(len(moves) + 1)
    evals[6] = [None, 5, "h5f7", ""]
    evals[7] = [-500, None, "", ""]  # still +5 after my move
    assert find_missed(moves, "white", evals) == []
    evals[7] = [-100, None, "", ""]
    assert len(find_missed(moves, "white", evals)) == 1


def test_a_damaged_game_stops_where_it_breaks():
    moves = SCHOLAR + ["Kxe9", "a6"]
    evals = flat(len(moves) + 1)
    evals[6] = [None, 1, "h5f7", ""]
    assert find_missed(moves, "white", evals) == []
