"""The tree of my games, and the routes that read the games."""

from datetime import date

import pytest

from config.api import api
from config.testing import LoggedInClient
from games.chess_utils import START_KEY, board_from, position_key
from games.models import SiteAccount
from games.testing import SAMPLE_PGN, pgn
from games.tree import GameFilters, games_through, load_graph, moves_from, openings_summary

client = LoggedInClient(api)
WHITE = GameFilters(color="white")


def key_of(line: str) -> str:
    return position_key(board_from(line)[0])


def test_first_moves_are_counted(sample_games):
    moves = {e.san: e for e in moves_from(START_KEY, WHITE)}
    assert moves["e4"].games == 2 and moves["Nf3"].games == 1
    assert (moves["e4"].wins, moves["e4"].losses) == (1, 1)
    assert moves["e4"].score == 50.0
    assert moves["e4"].last_played.isoformat() == "2026-10-02T00:00:00+00:00"


def test_transpositions_merge(sample_games):
    moves = {e.san: e for e in moves_from(key_of("e4 e5 Nf3 Nc6"), WHITE)}
    assert moves["Bb5"].games == 2  # one via 1.e4, one via 1.Nf3
    assert moves["Bc4"].games == 1
    assert (moves["Bb5"].wins, moves["Bb5"].draws) == (1, 1)


def test_filters_narrow_the_games(sample_games):
    blitz = GameFilters(color="white", time_classes=("blitz",))
    assert [e.san for e in moves_from(key_of("e4 e5 Nf3 Nc6"), blitz)] == ["Bc4"]
    strong = GameFilters(color="white", min_opponent_elo=1600)
    assert sum(e.games for e in moves_from(START_KEY, strong)) == 1
    weak = GameFilters(color="white", max_opponent_elo=1600)
    assert sum(e.games for e in moves_from(START_KEY, weak)) == 2
    recent = GameFilters(color="white", since=date(2026, 10, 3))
    assert [e.san for e in moves_from(START_KEY, recent)] == ["Nf3"]
    early = GameFilters(color="white", until=date(2026, 10, 1))
    assert [e.games for e in moves_from(START_KEY, early)] == [1]
    black = GameFilters(color="black")
    assert [e.san for e in moves_from(START_KEY, black)] == ["e4"]
    assert moves_from(START_KEY, GameFilters(color="white", platform="lichess")) == []
    assert len(moves_from(START_KEY, GameFilters(color="white", platform="pgn"))) == 2


def test_graph_paths(sample_games):
    graph = load_graph(WHITE)
    assert graph.line_to(key_of("e4 e5 Nf3 Nc6")) in (
        ["e4", "e5", "Nf3", "Nc6"],
        ["Nf3", "Nc6", "e4", "e5"],
    )
    assert graph.games_at(START_KEY) == 3
    assert graph.is_my_turn(START_KEY)
    assert [e.san for e in graph.moves(START_KEY)] == ["e4", "Nf3"]  # most played first


def test_games_through_a_position(sample_games):
    through = games_through(key_of("e4 e5 Nf3 Nc6"), WHITE)
    assert [g["opponent"] for g in through] == ["cat", "bob", "ann"]  # newest first
    assert [g["opponent"] for g in games_through(START_KEY, WHITE, limit=2)] == ["cat", "bob"]
    assert through[0]["my_result"] == "draw" and through[0]["url"] is None


@pytest.mark.django_db
def test_a_game_repeating_a_position_counts_once():
    """Knights out and back: the start position is reached twice in the same game."""
    SiteAccount.objects.create(platform="chesscom", username="me")
    from games.ingest import import_pgn_text

    import_pgn_text(pgn("me", "x", "1-0", "1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6"))
    (edge,) = moves_from(START_KEY, WHITE)
    assert (edge.san, edge.games) == ("Nf3", 1)


def test_openings_summary_groups_by_family(sample_games):
    families = {f["family"]: f for f in openings_summary(WHITE)}
    assert families["Ruy Lopez"]["games"] == 2
    assert families["Ruy Lopez"]["score"] == 75.0
    assert families["Italian Game"]["games"] == 1
    assert families["Ruy Lopez"]["line"].startswith("e4 e5 Nf3 Nc6 Bb5")


def test_games_routes(sample_games):
    summary = client.get("/games/summary").json()
    assert summary["games"] == 4
    assert summary["by_platform"] == {"pgn": 4}
    assert summary["by_color"] == {"white": 3, "black": 1, "unknown": 0}
    assert summary["last_played"] == "2026-10-04T00:00:00+00:00"
    games = client.get("/games", params={"color": "white", "limit": 2}).json()
    assert [g["opponent"] for g in games] == ["cat", "bob"]
    assert isinstance(games[0]["id"], int)
    assert client.get("/games", params={"color": "green"}).status_code == 400


@pytest.mark.django_db
def test_accounts_routes():
    assert client.get("/accounts").json() == {"chesscom": None, "lichess": None}
    saved = client.put("/accounts", json={"chesscom": " Moi ", "lichess": ""}).json()
    assert saved == {"chesscom": {"username": "Moi", "last_synced_at": None}, "lichess": None}

    # Same name in another case: nothing restarts. Another name: the sync starts over.
    SiteAccount.objects.filter(pk="chesscom").update(sync_cursor="2026/10")
    client.put("/accounts", json={"chesscom": "moi"})
    assert SiteAccount.objects.get(pk="chesscom").sync_cursor == "2026/10"
    client.put("/accounts", json={"chesscom": "autre"})
    assert SiteAccount.objects.get(pk="chesscom").sync_cursor == ""

    # A field that is not sent is left alone; an empty one removes the account.
    client.put("/accounts", json={"lichess": "moi"})
    assert SiteAccount.objects.count() == 2
    client.put("/accounts", json={"chesscom": None})
    assert list(SiteAccount.objects.values_list("platform", flat=True)) == ["lichess"]


@pytest.mark.django_db
def test_sync_needs_an_account():
    response = client.post("/sync", json={})
    assert response.status_code == 400
    assert "nom d'utilisateur" in response.json()["detail"]
    assert client.get("/sync/status").json()["status"] == "idle"
    assert client.post("/sync/stop").json()["status"] == "idle"


@pytest.mark.django_db
def test_upload_pgn_route():
    SiteAccount.objects.create(platform="chesscom", username="me")
    response = client.post("/games/upload-pgn", data=SAMPLE_PGN.encode())
    assert response.status_code == 201, response.content
    assert response.json() == {"found": 4, "imported": 4, "unknown_side": 0, "deviations": 0}
    # A file from an older tool, in latin-1, naming me by my real name.
    old = pgn("Füchs, Thé", "y", "1-0", "1. d4 d5").encode("latin-1")
    response = client.post("/games/upload-pgn", data=old, params={"player": "füchs, thé"})
    assert response.json()["imported"] == 1 and response.json()["unknown_side"] == 0
    assert client.post("/games/upload-pgn", data=b"  ").status_code == 400
    assert client.post("/games/upload-pgn", data=b"pas un pgn").json() == {
        "detail": "Aucune partie lisible dans ce PGN."
    }
