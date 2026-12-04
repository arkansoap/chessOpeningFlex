"""Sample games shared by the tests of every app."""


def pgn(
    white: str,
    black: str,
    result: str,
    moves: str,
    date: str = "2026.10.01",
    time_control: str = "600",
    white_elo: int = 1500,
    black_elo: int = 1500,
) -> str:
    return (
        f'[Event "Rated game"]\n[White "{white}"]\n[Black "{black}"]\n[Result "{result}"]\n'
        f'[Date "{date}"]\n[TimeControl "{time_control}"]\n'
        f'[WhiteElo "{white_elo}"]\n[BlackElo "{black_elo}"]\n\n{moves} {result}\n\n'
    )


# Four games of "me". A and C reach the same position by different move orders.
SAMPLE_PGN = (
    pgn("me", "ann", "1-0", "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6", date="2026.10.01")
    + pgn(
        "me",
        "bob",
        "0-1",
        "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5",
        date="2026.10.02",
        time_control="180",
        black_elo=1700,
    )
    + pgn("me", "cat", "1/2-1/2", "1. Nf3 Nc6 2. e4 e5 3. Bb5 Nf6", date="2026.10.03")
    + pgn("dan", "me", "0-1", "1. e4 c5 2. Nf3 d6", date="2026.10.04")
)
