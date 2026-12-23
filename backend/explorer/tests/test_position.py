"""The per-position view and the explorer routes."""

from analysis.models import PositionEval
from config.api import api
from config.testing import LoggedInClient, rep_url
from explorer.position_view import position_view
from games.chess_utils import board_from, position_key
from games.tree import GameFilters

client = LoggedInClient(api)
WHITE = GameFilters(color="white")


def key_of(line: str) -> str:
    return position_key(board_from(line)[0])


def test_position_view(sample_games):
    view = position_view(WHITE, line="1. e4 e5 2. Nf3 Nc6")
    assert view["my_turn"] is True and view["games"] == 3
    assert view["line"] == ["e4", "e5", "Nf3", "Nc6"]
    assert [m["san"] for m in view["moves"]] == ["Bb5", "Bc4"]
    assert view["opening"]["name"].startswith("King's Knight Opening")
    assert len(view["recent_games"]) == 3
    assert (view["wins"], view["draws"], view["losses"], view["score"]) == (1, 1, 1, 50.0)
    assert view["eval"] is None and view["repertoire"] is None

    opp = position_view(WHITE, line="e4")
    assert opp["my_turn"] is False
    assert opp["moves"][0]["covered"] is False


def test_position_view_shows_the_engine_opinion(sample_games):
    spanish = key_of("e4 e5 Nf3 Nc6")
    PositionEval.objects.create(key=spanish, depth=16, cp=80, best_uci="d2d4", best_san="d4")
    # After Bb5 Black is to move and stands better by 1.2: seen from White, -1.2.
    PositionEval.objects.create(key=key_of("e4 e5 Nf3 Nc6 Bb5"), depth=16, cp=120)
    view = position_view(WHITE, line="e4 e5 Nf3 Nc6")
    assert view["eval"] == {
        "cp": 80, "mate": None, "depth": 16, "best_san": "d4", "best_uci": "d2d4", "pv_san": None,
    }  # fmt: skip
    moves = {m["san"]: m for m in view["moves"]}
    # The engine's move is listed although I never played it.
    assert moves["d4"]["games"] == 0 and moves["d4"]["is_best"] is True
    assert moves["Bb5"]["eval"] == {"cp": -120, "mate": None, "depth": 16}
    assert moves["Bb5"]["severity"] == "gaffe" and moves["Bb5"]["loss"] > 15
    assert moves["Bc4"]["loss"] is None and moves["Bc4"]["severity"] is None


def test_position_api(sample_games):
    resp = client.get("/explorer/position", params={"color": "white", "line": "e4 e5"})
    assert resp.status_code == 200
    assert resp.json()["moves"][0]["san"] == "Nf3"
    bad = client.get("/explorer/position", params={"color": "white", "line": "e4 Ke2"})
    assert bad.status_code == 400
    assert bad.json() == {"detail": "Coup illégal « Ke2 » après e4"}
    assert client.get("/explorer/position", params={"line": "e4"}).status_code == 400  # no colour
    by_fen = client.get(
        "/explorer/position", params={"color": "black", "fen": board_from("e4")[0].fen()}
    ).json()
    assert by_fen["my_turn"] is True and [m["san"] for m in by_fen["moves"]] == ["c5"]
    openings = client.get("/explorer/openings", params={"color": "black"}).json()
    assert openings[0]["family"] == "Sicilian Defense"
    blitz = client.get(
        "/explorer/position", params={"color": "white", "time_class": "blitz,nimporte"}
    ).json()
    assert blitz["games"] == 1


def test_last_move_can_be_adopted(sample_games):
    """A move never played in my games is added by playing it, then starring it."""
    view = client.get("/explorer/position", params={"color": "white", "line": "d4"}).json()
    assert view["games"] == 0
    assert view["last_move"] == {
        "san": "d4", "uci": "d2d4", "is_repertoire": False, "repertoire_move": None,
        "repertoire_branch": 0, "elsewhere": [],
    }  # fmt: skip
    client.put(rep_url("white", "/entry"), json={"line": "", "move": "d4"})
    view = client.get("/explorer/position", params={"color": "white", "line": "d4"}).json()
    assert view["last_move"]["is_repertoire"] is True
    other = client.get("/explorer/position", params={"color": "white", "line": "e4"}).json()
    assert other["last_move"]["is_repertoire"] is False
    assert other["last_move"]["repertoire_move"] == "d4"
    # Replacing a move with no follow-up loses nothing.
    assert other["last_move"]["repertoire_branch"] == 1
    # On my own turn there is no "last move of mine".
    mine = client.get("/explorer/position", params={"color": "white", "line": "d4 d5"}).json()
    assert mine["last_move"] is None


def test_covered_replies_are_listed(sample_games):
    """After 1.e4, a reply I have an answer to shows up even if nobody played it."""
    client.put(rep_url("white", "/entry"), json={"line": "e4 c6", "move": "d4"})
    view = client.get("/explorer/position", params={"color": "white", "line": "e4"}).json()
    moves = {m["san"]: m for m in view["moves"]}
    assert (moves["c6"]["games"], moves["c6"]["covered"], moves["c6"]["answer"]) == (0, True, "d4")
    assert moves["e5"]["covered"] is False and moves["e5"]["answer"] is None


def test_position_reads_the_chosen_repertoire(sample_games):
    from repertoire import services

    main = services.get_repertoire("white")
    london = services.create_repertoire("Londres", "white")
    client.put(rep_url("white", "/entry"), json={"line": "", "move": "e4"})
    client.put(f"/repertoires/{london.id}/entry", json={"line": "", "move": "d4"})
    default = client.get("/explorer/position", params={"color": "white", "line": ""}).json()
    assert default["repertoire_id"] == main.id and default["repertoire"]["move_san"] == "e4"
    assert default["other_repertoires"] == [{"id": london.id, "name": "Londres", "move_san": "d4"}]
    chosen = client.get(
        "/explorer/position", params={"color": "white", "line": "", "repertoire": london.id}
    ).json()
    assert chosen["repertoire_name"] == "Londres" and chosen["repertoire"]["move_san"] == "d4"
    assert next(m for m in chosen["moves"] if m["san"] == "d4")["is_repertoire"]
    # A repertoire of the other colour falls back on the default one.
    black = services.get_repertoire("black")
    other = client.get(
        "/explorer/position", params={"color": "white", "line": "", "repertoire": black.id}
    ).json()
    assert other["repertoire_id"] == main.id


def test_replacing_a_move_reports_its_line(sample_games):
    """Before replacing 1.d4, the screen learns how many of my moves follow it, and what
    my other repertoires play there, to offer moving the old line away."""
    from repertoire import services

    client.put(rep_url("white", "/entry"), json={"line": "", "move": "d4"})
    client.put(rep_url("white", "/entry"), json={"line": "d4 d5", "move": "c4"})
    client.put(rep_url("white", "/entry"), json={"line": "d4 Nf6", "move": "c4"})
    london = services.create_repertoire("Londres", "white")
    client.put(f"/repertoires/{london.id}/entry", json={"line": "", "move": "Nf3"})
    view = client.get("/explorer/position", params={"color": "white", "line": "e4"}).json()
    assert view["last_move"]["repertoire_move"] == "d4"
    assert view["last_move"]["repertoire_branch"] == 3
    elsewhere = [{"id": london.id, "name": "Londres", "move_san": "Nf3"}]
    assert view["last_move"]["elsewhere"] == elsewhere
    # Playing my own move again: nothing would be replaced.
    same = client.get("/explorer/position", params={"color": "white", "line": "d4"}).json()
    assert same["last_move"]["repertoire_branch"] == 0
