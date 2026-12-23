"""The themes of an exercise, read on its solution.

Simple and conservative rules, written for this app: a theme is only given when the
solution clearly uses it, typically when the piece it targets is then won.
"""

import chess

VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}

# In the order the screens show them.
THEMES = [
    "mate_in_1",
    "mate_in_2",
    "mate_in_3",
    "mate",
    "fork",
    "pin",
    "skewer",
    "discovered_attack",
    "hanging_piece",
    "promotion",
]

SLIDER_DIRECTIONS = {
    chess.BISHOP: [(1, 1), (1, -1), (-1, 1), (-1, -1)],
    chess.ROOK: [(1, 0), (-1, 0), (0, 1), (0, -1)],
    chess.QUEEN: [(1, 1), (1, -1), (-1, 1), (-1, -1), (1, 0), (-1, 0), (0, 1), (0, -1)],
}


def themes(fen: str, moves_uci: list[str], continuation: list[str] | None = None) -> list[str]:
    """`fen`: the position where I am to play; `moves_uci`: the solution, my move first;
    `continuation`: how the engine goes on after it, where the material is won."""
    board = chess.Board(fen)
    me = board.turn
    them = not me
    solution_end: chess.Board | None = None
    # Each of my moves: its index in the line, the position before and after it.
    mine: list[tuple[int, chess.Board, chess.Move, chess.Board]] = []
    for index, uci in enumerate([*moves_uci, *(continuation or [])]):
        if index == len(moves_uci):
            solution_end = board.copy(stack=False)
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            break
        before = board.copy(stack=False)
        board.push(move)
        if index % 2 == 0:
            mine.append((index, before, move, board.copy(stack=False)))
    if solution_end is None:
        solution_end = board

    def won_later(square: chess.Square, index: int) -> bool:
        """Whether one of my later moves captures on that square."""
        return any(
            j > index and before.is_capture(move) and move.to_square == square
            for j, before, move, _after in mine
        )

    found: set[str] = set()
    mated = solution_end.is_checkmate()
    if mated:
        count = (len(moves_uci) + 1) // 2
        found.add(f"mate_in_{count}" if count <= 3 else "mate")

    for index, before, move, after in mine:
        if index >= len(moves_uci):
            break
        if move.promotion:
            found.add("promotion")
        if index == 0 and _wins_hanging_piece(before, move, them):
            found.add("hanging_piece")
        if _forks(after, move, me, index, won_later, mated):
            found.add("fork")
        if _pins(after, me, index, won_later):
            found.add("pin")
        if _skewers(after, move, me, index, won_later):
            found.add("skewer")
        if _discovers(before, after, move, me, index, won_later):
            found.add("discovered_attack")
    return [theme for theme in THEMES if theme in found]


PIECES = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)


def _squares(board: chess.Board, color: chess.Color, types: tuple[int, ...]) -> chess.SquareSet:
    found = chess.SquareSet()
    for piece_type in types:
        found |= board.pieces(piece_type, color)
    return found


def _value(board: chess.Board, square: chess.Square) -> int:
    piece = board.piece_at(square)
    return VALUES[piece.piece_type] if piece else 0


def _wins_hanging_piece(before: chess.Board, move: chess.Move, them: chess.Color) -> bool:
    """The first move takes a piece nothing defended."""
    if not before.is_capture(move) or before.is_en_passant(move):
        return False
    return _value(before, move.to_square) >= 3 and not before.attackers(them, move.to_square)


def _forks(after, move, me, index, won_later, mated) -> bool:
    """The piece just moved attacks two targets at once (the king, or pieces worth more
    than it or undefended), and one of them is won, or the king is mated."""
    square = move.to_square
    attacker = _value(after, square)
    targets = []
    for target in after.attacks(square):
        piece = after.piece_at(target)
        if piece is None or piece.color == me:
            continue
        if piece.piece_type == chess.KING:
            targets.append(target)
        elif VALUES[piece.piece_type] >= 3 and (
            VALUES[piece.piece_type] > attacker or not after.attackers(not me, target)
        ):
            targets.append(target)
    if len(targets) < 2:
        return False
    pieces = [t for t in targets if after.piece_type_at(t) != chess.KING]
    return mated or any(won_later(t, index) for t in pieces)


def _pins(after, me, index, won_later) -> bool:
    """A piece of theirs, pinned to its king by one of mine, is attacked by a cheaper
    piece of mine or won later."""
    for square in _squares(after, not me, PIECES):
        if not after.is_pinned(not me, square):
            continue
        value = _value(after, square)
        cheaper = any(_value(after, a) < value for a in after.attackers(me, square))
        if cheaper or won_later(square, index):
            return True
    return False


def _skewers(after, move, me, index, won_later) -> bool:
    """The piece just moved, a bishop, rook or queen, attacks a valuable piece with a
    cheaper one behind it on the same line, which is then won."""
    piece = after.piece_at(move.to_square)
    if piece is None or piece.piece_type not in SLIDER_DIRECTIONS:
        return False
    for df, dr in SLIDER_DIRECTIONS[piece.piece_type]:
        hit = _ray(after, move.to_square, df, dr)
        if len(hit) < 2:
            continue
        front, behind = hit[0], hit[1]
        if after.color_at(front) == me or after.color_at(behind) == me:
            continue
        if _value(after, front) > _value(after, behind) and won_later(behind, index):
            return True
    return False


def _ray(board: chess.Board, square: chess.Square, df: int, dr: int) -> list[chess.Square]:
    """The first two occupied squares from `square` in one direction."""
    hit = []
    file, rank = chess.square_file(square), chess.square_rank(square)
    while len(hit) < 2:
        file, rank = file + df, rank + dr
        if not (0 <= file < 8 and 0 <= rank < 8):
            break
        target = chess.square(file, rank)
        if board.piece_at(target):
            hit.append(target)
    return hit


def _discovers(before, after, move, me, index, won_later) -> bool:
    """Moving a piece opens a line for another of mine, which now gives check or attacks a
    piece that is then won."""
    for square in _squares(after, me, SLIDERS):
        if square == move.to_square:
            continue
        new = after.attacks(square) & ~before.attacks(square)
        for target in new:
            piece = after.piece_at(target)
            if piece is None or piece.color == me:
                continue
            if piece.piece_type == chess.KING or (
                VALUES[piece.piece_type] >= 3 and won_later(target, index)
            ):
                return True
    return False
