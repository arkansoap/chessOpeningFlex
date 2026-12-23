"""Repertoire entries, coverage of my games, draft from games, PGN exchange."""

from datetime import timedelta

import pytest

from analysis.models import PositionEval
from config.api import api
from config.testing import LoggedInClient, rep_url
from games.chess_utils import board_from, position_key
from games.models import Game
from games.tree import GameFilters
from repertoire import adopt, coverage, pgn_io, services
from repertoire.models import Repertoire, RepertoireEntry

client = LoggedInClient(api)
WHITE = GameFilters(color="white")


def key_of(line: str) -> str:
    return position_key(board_from(line)[0])


def add(color: str, line: str, move: str, **kwargs):
    board, sans = board_from(line)
    return services.upsert_entry(color, board, sans, move, **kwargs)


@pytest.mark.django_db
def test_upsert_and_replace():
    entry, created = add("white", "", "e4", comment="centre")
    assert created and entry.move_uci == "e2e4" and entry.line_san == ""
    RepertoireEntry.objects.filter(pk=entry.pk).update(srs_level=5)
    same, changed = add("white", "", "e2e4")
    assert same.id == entry.id and not changed and same.srs_level == 5
    replaced, changed = add("white", "", "d4")
    assert changed and replaced.move_san == "d4" and replaced.srs_level == 0
    assert replaced.comment == "centre"
    replaced.refresh_from_db()
    assert (replaced.move_uci, replaced.srs_level, replaced.source) == ("d2d4", 0, "manual")
    assert services.summary("white")["entries"] == 1
    assert Repertoire.objects.get().name == "Blancs"


@pytest.mark.django_db
def test_the_note_can_change_without_touching_the_memory():
    entry, _ = add("white", "", "e4")
    RepertoireEntry.objects.filter(pk=entry.pk).update(srs_level=3)
    same, changed = add("white", "", "e4", comment="le centre")
    assert changed and same.srs_level == 3
    same.refresh_from_db()
    assert same.comment == "le centre"


@pytest.mark.django_db
def test_only_my_own_moves_are_accepted():
    with pytest.raises(services.RepertoireError):
        add("black", "", "e4")
    with pytest.raises(services.RepertoireError):
        add("white", "", "e5")
    with pytest.raises(services.RepertoireError):
        add("white", "", "e2e5")
    with pytest.raises(services.RepertoireError):
        services.get_repertoire("green")
    assert not RepertoireEntry.objects.exists()


def test_coverage_reports_gaps_and_deviations(sample_games):
    report = coverage.coverage(WHITE)
    assert report["games"] == 3 and report["with_gap"] == 3
    assert report["gaps"][0]["line"] == [] and report["gaps"][0]["games"] == 3

    add("white", "", "e4")
    add("white", "e4 e5", "Nf3")
    add("white", "e4 e5 Nf3 Nc6", "Bb5")
    report = coverage.coverage(WHITE)
    # Game A follows the repertoire, B plays Bc4 instead of Bb5, C starts 1.Nf3.
    assert (report["covered"], report["with_deviation"], report["with_gap"]) == (1, 2, 0)
    by_expected = {d["expected"]: d for d in report["deviations"]}
    assert by_expected["Bb5"]["played"] == [{"san": "Bc4", "games": 1}]
    assert by_expected["e4"]["played"] == [{"san": "Nf3", "games": 1}]
    assert by_expected["e4"]["last_played"] == "2026-10-03T00:00:00+00:00"
    assert report["average_followed"] == round((3 + 2 + 0) / 3, 1)
    # Filters apply: among my blitz games only B is left.
    blitz = coverage.coverage(GameFilters(color="white", time_classes=("blitz",)))
    assert (blitz["games"], blitz["with_deviation"]) == (1, 1)


def test_gap_after_an_unprepared_reply(sample_games):
    add("white", "", "e4")
    report = coverage.coverage(WHITE)
    gap = next(g for g in report["gaps"] if g["line"] == ["e4", "e5"])
    assert gap["games"] == 2 and gap["played"] == [{"san": "Nf3", "games": 2}]
    assert gap["opening"] == "King's Pawn Game"


def test_review_lists_recent_games(sample_games):
    add("white", "", "e4")
    add("white", "e4 e5", "Nf3")
    add("white", "e4 e5 Nf3 Nc6", "Bb5")
    review = coverage.review("white", limit=10)
    assert [r["game"]["opponent"] for r in review] == ["cat", "bob", "ann"]
    assert review[0]["status"] == "deviation" and review[0]["expected"] == "e4"
    assert review[1]["played"] == "Bc4" and review[1]["line"] == ["e4", "e5", "Nf3", "Nc6"]
    assert review[2]["status"] == "covered" and review[2]["followed"] == 3
    assert [r["game"]["opponent"] for r in coverage.review("white", limit=1)] == ["cat"]
    assert [r["game"]["opponent"] for r in coverage.review("black")] == ["dan"]


def test_new_games_send_missed_moves_back_to_training(sample_games):
    entry, _ = add("white", "e4 e5 Nf3 Nc6", "Bb5")
    add("white", "", "e4")
    add("white", "e4 e5", "Nf3")
    RepertoireEntry.objects.filter(pk=entry.pk).update(srs_level=6)
    bob = Game.objects.get(opponent="bob")
    assert coverage.flag_deviations([bob.id]) == 1
    entry.refresh_from_db()
    assert entry.srs_level == 0 and entry.lapses == 1 and entry.due_at is not None
    # The games where I followed my repertoire flag nothing.
    assert coverage.flag_deviations([Game.objects.get(opponent="ann").id]) == 0
    assert coverage.flag_deviations([]) == 0


def test_draft_follows_my_usual_moves(sample_games):
    proposal = adopt.propose(WHITE, min_games=2, min_share=0.6)
    lines = {tuple(a["line"]): a["san"] for a in proposal["additions"]}
    # 1.e4 in 2 of 3 games, then 2.Nf3 and 3.Bb5 (2 of 3 at that position).
    assert lines[()] == "e4" and lines[("e4", "e5")] == "Nf3"
    assert lines[("e4", "e5", "Nf3", "Nc6")] == "Bb5"
    strict = adopt.propose(WHITE, min_games=2, min_share=0.9)
    assert strict["additions"] == [] and strict["skipped"][0]["reason"] == "hesitation"
    assert not RepertoireEntry.objects.exists()

    result = adopt.apply(WHITE, min_games=2, min_share=0.6)
    assert result["added"] == 3
    assert set(RepertoireEntry.objects.values_list("source", flat=True)) == {"adopted"}
    assert adopt.apply(WHITE, min_games=2, min_share=0.6)["added"] == 0


def test_draft_leaves_out_leaks(sample_games):
    PositionEval.objects.create(key=key_of(""), depth=16, cp=30, best_uci="d2d4", best_san="d4")
    PositionEval.objects.create(key=key_of("e4"), depth=16, cp=250)  # 1.e4 "loses" 2.8 pawns
    proposal = adopt.propose(WHITE, min_games=2, min_share=0.6)
    assert proposal["additions"] == []
    assert proposal["skipped"][0]["reason"] == "leak" and proposal["skipped"][0]["best_san"] == "d4"


def test_draft_can_wait_for_the_engine(sample_games):
    proposal = adopt.propose(WHITE, min_games=2, min_share=0.6, require_eval=True)
    assert proposal["additions"] == [] and proposal["skipped"][0]["reason"] == "not_analysed"


@pytest.mark.django_db
def test_pgn_round_trip():
    add("black", "e4", "c5", comment="Sicilienne")
    add("black", "e4 c5 Nf3", "d6")
    add("black", "e4 c5 Nc3", "Nc6")
    add("black", "d4", "Nf6")
    text = pgn_io.export_pgn("black")
    assert "{ Sicilienne }" in text and "2. Nf3 ( 2. Nc3 Nc6 ) 2... d6" in text

    RepertoireEntry.objects.all().delete()
    assert pgn_io.import_pgn("black", text) == {"added": 4, "updated": 0, "kept": 0}
    moves = services.moves_by_key("black")
    assert moves[key_of("e4 c5 Nc3")] == "Nc6" and moves[key_of("d4")] == "Nf6"
    assert RepertoireEntry.objects.get(position_key=key_of("e4")).comment == "Sicilienne"
    again = pgn_io.import_pgn("black", text)
    assert again == {"added": 0, "updated": 0, "kept": 4}


@pytest.mark.django_db
def test_import_keeps_my_choice_unless_overwrite():
    add("white", "", "d4")
    assert pgn_io.import_pgn("white", "1. e4 e5 2. Nf3 *")["kept"] == 1
    assert services.moves_by_key("white")[key_of("")] == "d4"
    assert pgn_io.import_pgn("white", "1. e4 e5 2. Nf3 *", overwrite=True)["updated"] == 1
    assert services.moves_by_key("white")[key_of("")] == "e4"


@pytest.mark.django_db
def test_isolated_entry_is_exported():
    add("white", "e4 e5 Nf3 Nc6", "Bb5")  # nothing chosen before it
    text = pgn_io.export_pgn("white")
    assert "3. Bb5" in text


def test_repertoire_api(sample_games):
    put = client.put(rep_url("white", "/entry"), json={"line": "", "move": "e4"})
    assert put.status_code == 200 and put.json()["move_san"] == "e4"
    assert put.json()["comment"] is None and isinstance(put.json()["id"], int)
    wrong = client.put(rep_url("white", "/entry"), json={"line": "e4", "move": "e5"})
    assert wrong.status_code == 400 and "adversaire" in wrong.json()["detail"]
    assert client.get("/repertoires/999999").status_code == 404
    rep = client.get(rep_url("white")).json()
    assert rep["entries"] == 1 and rep["items"][0]["opening"]
    assert (rep["name"], rep["new"], rep["due"], rep["levels"]) == ("Blancs", 1, 0, {"0": 1})
    view = client.get("/explorer/position", params={"color": "white", "line": ""}).json()
    assert view["repertoire"]["move_san"] == "e4"
    assert next(m for m in view["moves"] if m["san"] == "e4")["is_repertoire"] is True
    cov = client.get("/repertoire/coverage", params={"color": "white"}).json()
    assert cov["with_deviation"] == 1 and cov["with_gap"] == 2
    review = client.get("/repertoire/white/review", params={"limit": 2}).json()
    assert [r["status"] for r in review] == ["deviation", "gap"]

    entry_id = put.json()["id"]
    patched = client.patch(f"/repertoire/entry/{entry_id}", json={"comment": " plan "})
    assert patched.json()["comment"] == "plan"
    assert (
        client.patch(f"/repertoire/entry/{entry_id}", json={"comment": ""}).json()["comment"]
        is None
    )
    assert client.patch("/repertoire/entry/999999", json={"comment": "x"}).status_code == 404

    export = client.get(rep_url("white", "/export.pgn"))
    assert "1. e4" in export.content.decode()
    assert export["Content-Type"] == "application/x-chess-pgn"
    assert export["Content-Disposition"] == 'attachment; filename="repertoire-blancs.pgn"'

    draft = client.post(
        rep_url("white", "/adopt"),
        params={"color": "white"},
        json={"min_games": 2, "min_share": 0.6},
    ).json()
    assert draft["added"] == 0 and len(draft["additions"]) == 2
    assert RepertoireEntry.objects.count() == 1  # a preview adds nothing
    applied = client.post(
        rep_url("white", "/adopt"),
        params={"color": "white"},
        json={"min_games": 2, "min_share": 0.6, "dry_run": False},
    ).json()
    assert applied["added"] == 2 and RepertoireEntry.objects.count() == 3

    assert client.delete(f"/repertoire/entry/{entry_id}").status_code == 204
    assert client.delete(f"/repertoire/entry/{entry_id}").status_code == 404
    assert client.get(rep_url("white")).json()["entries"] == 2


@pytest.mark.django_db
def test_import_pgn_route():
    response = client.post(rep_url("black", "/import-pgn"), data=b"1. e4 c5 2. Nf3 d6 *")
    assert response.json() == {"added": 2, "updated": 0, "kept": 0}
    again = client.post(
        rep_url("black", "/import-pgn"), data=b"1. e4 e5 *", params={"overwrite": "true"}
    )
    assert again.json() == {"added": 0, "updated": 1, "kept": 0}
    assert client.post(rep_url("black", "/import-pgn"), data=b"").status_code == 400


@pytest.mark.django_db
def test_changing_the_move_dates_the_choice():
    add("white", "", "d4")
    entry = RepertoireEntry.objects.get()
    RepertoireEntry.objects.update(chosen_at=entry.created_at - timedelta(days=30))
    old = RepertoireEntry.objects.get().chosen_at
    # A note alone keeps the date; another move renews it.
    add("white", "", "d4", comment="Le plan")
    assert RepertoireEntry.objects.get().chosen_at == old
    add("white", "", "e4")
    assert RepertoireEntry.objects.get().chosen_at > old


@pytest.mark.django_db
def test_choosing_a_deep_move_fills_my_earlier_moves():
    add("white", "", "e4")
    put = client.put(rep_url("white", "/entry"), json={"line": "e4 e5 Nf3 Nc6", "move": "Bb5"})
    filled = put.json()["filled"]
    # 1.e4 was there already; 2.Nf3 is added, never the opponent's moves.
    assert filled == {"added": [{"ply": 2, "san": "Nf3"}], "conflicts": []}
    nf3 = RepertoireEntry.objects.get(move_san="Nf3")
    assert nf3.line_san == "e4 e5" and nf3.source == "fill"
    assert services.moves_by_key("white") == {
        key_of(""): "e4",
        key_of("e4 e5"): "Nf3",
        key_of("e4 e5 Nf3 Nc6"): "Bb5",
    }


@pytest.mark.django_db
def test_filling_never_overwrites_and_reports_the_conflict():
    add("black", "e4", "c5")
    put = client.put(rep_url("black", "/entry"), json={"line": "e4 e5 Nf3", "move": "Nc6"})
    assert put.json()["filled"] == {
        "added": [],
        "conflicts": [{"ply": 1, "san": "e5", "repertoire_move": "c5"}],
    }
    assert services.moves_by_key("black")[key_of("e4")] == "c5"
    # Filling can be turned off.
    RepertoireEntry.objects.all().delete()
    client.put(rep_url("black", "/entry"), json={"line": "e4 e5 Nf3", "move": "Nc6", "fill": False})
    assert RepertoireEntry.objects.count() == 1


def _walk(nodes):
    for node in nodes:
        yield node
        yield from _walk(node["children"])


def test_tree_of_my_repertoire(sample_games):
    # Sample games as White: 1.e4 e5 2.Nf3 Nc6 3.Bb5 / 3.Bc4, and 1.Nf3 Nc6 2.e4 e5 3.Bb5.
    add("white", "", "e4")
    add("white", "e4 e5", "Nf3")
    add("white", "e4 e5 Nf3 Nc6", "Bb5")
    add("white", "e4 c5", "Nf3")
    add("white", "e4 e5 Nf3 Nf6 Nxe5 d6", "Nf3")  # after a reply the tree does not reach
    data = client.get(rep_url("white", "/tree"), params={"color": "white"}).json()
    [e4] = data["children"]
    assert e4["san"] == "e4" and e4["mine"] and e4["ply"] == 0 and e4["games"] == 2
    replies = {n["san"]: n for n in e4["children"]}
    # e5 is played in my games; c5 never, but I have a move after it.
    assert replies["e5"]["covered"] and replies["e5"]["games"] == 2
    assert replies["c5"]["covered"] and replies["c5"]["games"] == 0
    nf3 = replies["e5"]["children"][0]
    nc6 = next(n for n in nf3["children"] if n["san"] == "Nc6")
    assert nc6["line"] == ["e4", "e5", "Nf3", "Nc6"] and nc6["games"] == 2
    [bb5] = nc6["children"]
    assert bb5["san"] == "Bb5" and bb5["entry_id"] and bb5["srs_level"] == 0
    # Replies of my games after Bb5 that I have no move after: uncovered leaves (Nf6 comes
    # from the game that transposes from 1.Nf3).
    assert sorted((n["san"], n["covered"]) for n in bb5["children"]) == [
        ("Nf6", False),
        ("a6", False),
    ]
    assert data["placed"] == 4
    assert [u["move_san"] for u in data["unreached"]] == ["Nf3"]


@pytest.mark.django_db
def test_tree_expands_a_transposed_position_once():
    add("white", "", "Nf3")
    add("white", "Nf3 Nf6", "g3")
    add("white", "Nf3 Nf6 g3 g6", "Bg2")
    # 1.Nf3 Nf6 2.g3 g6 and 1.Nf3 g6 2.g3 Nf6 reach the same position.
    add("white", "Nf3 g6", "g3")
    data = client.get(rep_url("white", "/tree"), params={"color": "white"}).json()
    nodes = list(_walk(data["children"]))
    assert sum(1 for n in nodes if n["san"] == "Bg2") == 1
    assert sum(1 for n in nodes if n.get("transposition")) == 1
    assert data["unreached"] == []


@pytest.mark.django_db
def test_managing_repertoires():
    listed = client.get("/repertoires").json()
    assert [(r["name"], r["color"]) for r in listed] == [("Blancs", "white"), ("Noirs", "black")]
    made = client.post("/repertoires", json={"name": "  Blancs   agressif ", "color": "white"})
    assert made.status_code == 200 and made.json()["name"] == "Blancs agressif"
    rid = made.json()["id"]
    again = client.post("/repertoires", json={"name": "blancs AGRESSIF", "color": "white"})
    assert again.status_code == 400 and "existe déjà" in again.json()["detail"]
    # The same name is free for the other colour.
    assert (
        client.post("/repertoires", json={"name": "Blancs agressif", "color": "black"}).status_code
        == 200
    )
    assert client.post("/repertoires", json={"name": " ", "color": "white"}).status_code == 400
    white = client.get("/repertoires", params={"color": "white"}).json()
    assert [r["name"] for r in white] == ["Blancs", "Blancs agressif"]
    # The default repertoire of the colour stays the first one.
    assert services.get_repertoire("white").name == "Blancs"

    renamed = client.patch(f"/repertoires/{rid}", json={"name": "Italienne"})
    assert renamed.json()["name"] == "Italienne"
    client.put(f"/repertoires/{rid}/entry", json={"line": "e4 e5", "move": "Nf3"})
    assert client.get(f"/repertoires/{rid}").json()["entries"] == 2  # with 1.e4 filled
    assert client.delete(f"/repertoires/{rid}").json() == {"deleted_moves": 2}
    assert client.get(f"/repertoires/{rid}").status_code == 404
    only = services.get_repertoire("white").id
    last = client.delete(f"/repertoires/{only}")
    assert last.status_code == 400 and "seul répertoire" in last.json()["detail"]


@pytest.mark.django_db
def test_a_twin_starts_from_what_is_already_learnt():
    first = add("white", "", "e4")[0]
    RepertoireEntry.objects.filter(pk=first.pk).update(srs_level=4, reviews=5, lapses=1)
    other = services.create_repertoire("Italienne", "white")
    twin, _ = add(other, "", "e4")
    assert (twin.srs_level, twin.reviews, twin.lapses) == (4, 5, 1)
    # Another move is a new thing to learn; back to the twin's move, its state returns.
    changed, _ = add(other, "", "d4")
    assert (changed.srs_level, changed.reviews) == (0, 0)
    back, _ = add(other, "", "e4")
    assert (back.srs_level, back.reviews) == (4, 5)


@pytest.mark.django_db
def test_moving_and_copying_a_branch():
    for line, move in [
        ("", "e4"),
        ("e4 e5", "Nf3"),
        ("e4 e5 Nf3 Nc6", "Bc4"),
        ("e4 e5 Nf3 Nc6 Bc4 Bc5", "c3"),
        ("e4 e5 Nf3 Nc6 Bc4 Nf6", "d3"),
        ("e4 c5", "Nf3"),
    ]:
        add("white", line, move)
    main = services.get_repertoire("white")
    italian = services.create_repertoire("Italienne", "white")
    copied = client.post(
        f"/repertoires/{main.id}/branch",
        json={"line": "e4 e5 Nf3 Nc6", "target": italian.id, "mode": "copy"},
    ).json()
    # Bc4, c3 and d3 copied; 1.e4 and 2.Nf3 filled so that the branch is reached.
    assert copied["moved"] == 3 and copied["conflicts"] == []
    assert [m["san"] for m in copied["filled"]["added"]] == ["e4", "Nf3"]
    assert main.entries.count() == 6 and italian.entries.count() == 5

    sicilian = services.create_repertoire("Sicilienne", "white")
    add(sicilian, "", "e4")
    moved = client.post(
        f"/repertoires/{main.id}/branch", json={"line": "e4 c5", "target": sicilian.id}
    ).json()
    assert moved["moved"] == 1 and moved["filled"]["added"] == []
    assert services.moves_by_key(sicilian) == {key_of(""): "e4", key_of("e4 c5"): "Nf3"}
    assert key_of("e4 c5") not in services.moves_by_key(main)

    # Where the target plays another move, the move stays and is reported.
    other = services.create_repertoire("Autre", "white")
    add(other, "e4 e5 Nf3 Nc6", "Bb5")
    clash = client.post(
        f"/repertoires/{main.id}/branch", json={"line": "e4 e5 Nf3 Nc6", "target": other.id}
    ).json()
    assert (
        clash["conflicts"][0]["san"] == "Bc4" and clash["conflicts"][0]["repertoire_move"] == "Bb5"
    )
    assert services.moves_by_key(main)[key_of("e4 e5 Nf3 Nc6")] == "Bc4"
    black = services.get_repertoire("black")
    wrong = client.post(f"/repertoires/{main.id}/branch", json={"line": "", "target": black.id})
    assert wrong.status_code == 400
    empty = client.post(f"/repertoires/{main.id}/branch", json={"line": "d4", "target": other.id})
    assert empty.status_code == 400


def test_games_belong_to_the_repertoire_they_follow(sample_games):
    # White games: A 1.e4 e5 2.Nf3 Nc6 3.Bb5, B 1.e4 e5 2.Nf3 Nc6 3.Bc4, C 1.Nf3 Nc6 2.e4.
    main = services.get_repertoire("white")
    reti = services.create_repertoire("Réti", "white")
    add(main, "", "e4")
    add(main, "e4 e5", "Nf3")
    add(reti, "", "Nf3")
    all_games = coverage.coverage(GameFilters(color="white"))
    assert all_games["games"] == 3 and all_games["with_gap"] == 3
    # A and B stop after 2...Nc6 in the main one; C after 1...Nc6 in the Réti.
    gaps = {tuple(g["line"]): g for g in all_games["gaps"]}
    assert gaps[("e4", "e5", "Nf3", "Nc6")]["repertoire_ids"] == [main.id]
    assert gaps[("Nf3", "Nc6")]["repertoire_ids"] == [reti.id]
    assert coverage.coverage(GameFilters(color="white"), reti.id)["games"] == 1
    assert coverage.coverage(GameFilters(color="white"), main.id)["games"] == 2
    review = client.get("/repertoire/white/review", params={"repertoire": reti.id}).json()
    assert [r["line"] for r in review] == [["Nf3", "Nc6"]]
