"""Batch analysis and leak detection, with a scripted engine."""

from datetime import UTC, datetime

import chess
import pytest

from analysis import leaks
from analysis.engine import evaluate
from analysis.models import PositionEval
from config.api import api
from config.testing import LoggedInClient, rep_url
from games.chess_utils import board_from, position_key, win_percent
from games.tree import GameFilters, load_graph
from jobs.services import JobState
from repertoire.models import RepertoireEntry
from repertoire.services import Choice

client = LoggedInClient(api)
WHITE = GameFilters(color="white")


def key_of(line: str) -> str:
    return position_key(board_from(line)[0])


class ScriptedEngine:
    """Returns a fixed evaluation per position, +20 for the mover otherwise."""

    def __init__(self, script: dict[str, dict] | None = None):
        self.script = script or {}
        self.calls = 0

    def analyse(self, board: chess.Board, depth: int | None = None) -> dict:
        self.calls += 1
        base = {
            "cp": 20,
            "mate": None,
            "best_uci": None,
            "best_san": None,
            "pv_san": "",
            "depth": depth or 16,
        }
        return {**base, **self.script.get(position_key(board), {})}


def test_win_percent_curve():
    assert win_percent(0, None) == 50
    assert 58 < win_percent(100, None) < 60
    assert win_percent(None, 3) == 100 and win_percent(None, -2) == 0


def test_targets_are_my_repeated_positions(sample_games):
    graph = load_graph(WHITE)
    targets = {t.key: t.weight for t in leaks.analysis_targets(graph, min_games=2)}
    spanish = key_of("e4 e5 Nf3 Nc6")
    assert targets[spanish] == 3  # reached three times, I am to move
    assert key_of("e4 e5 Nf3 Nc6 Bb5") in targets  # after my repeated move
    assert key_of("e4 e5 Nf3 Nc6 Bc4") not in targets  # played only once
    assert key_of("e4") in targets  # after 1.e4, played twice


def test_targets_stop_at_the_analysed_depth(sample_games, settings):
    settings.MAX_ANALYSED_PLIES = 4
    graph = load_graph(WHITE)
    assert key_of("e4 e5 Nf3 Nc6") not in {t.key for t in leaks.analysis_targets(graph, 2)}


def test_analysis_fills_the_cache_once(sample_games):
    engine = ScriptedEngine()
    state = JobState(kind="analysis")
    analysed = leaks.run_analysis(state, min_games=2, engine=engine)
    assert analysed == engine.calls > 0 and state.done == state.total
    assert state.result == {"analysed": analysed}
    assert PositionEval.objects.count() == analysed
    # A second run has nothing left to do.
    assert leaks.run_analysis(JobState(kind="analysis"), min_games=2, engine=engine) == 0
    assert leaks.pending_targets(2)[0] == []
    # A deeper analysis is asked: everything is pending again.
    assert len(leaks.pending_targets(2, depth=20)[0]) == analysed


def test_analysis_stops_when_asked(sample_games):
    engine = ScriptedEngine()
    state = JobState(kind="analysis")
    state._stop.set()
    assert leaks.run_analysis(state, min_games=2, engine=engine) == 0
    assert engine.calls == 0 and state.total > 0


@pytest.mark.django_db
def test_evaluate_reads_the_cache_unless_deeper_is_asked():
    engine = ScriptedEngine()
    board = chess.Board()
    first = evaluate(board, 12, engine)
    assert (first.depth, first.cp, first.best_uci, first.pv_san) == (12, 20, "", "")
    evaluate(board, 10, engine)
    assert engine.calls == 1
    assert evaluate(board, 18, engine).depth == 18
    assert engine.calls == 2 and PositionEval.objects.count() == 1


def test_leak_is_found_and_ranked(sample_games):
    spanish = key_of("e4 e5 Nf3 Nc6")
    engine = ScriptedEngine(
        {
            # Before my move: +0.8 for me, best is Bc4.
            spanish: {"cp": 80, "best_uci": "f1c4", "best_san": "Bc4"},
            # After my usual Bb5 the opponent is better by 1.2: I lost about 2 pawns.
            key_of("e4 e5 Nf3 Nc6 Bb5"): {"cp": 120},
        }
    )
    leaks.run_analysis(JobState(kind="analysis"), min_games=2, engine=engine)
    bc4 = Choice("Bc4", "f1c4", datetime(2026, 12, 1, tzinfo=UTC), 2)
    found = leaks.find_leaks(WHITE, min_games=2, repertoire={spanish: [bc4]})
    assert len(found) == 1
    leak = found[0]
    assert leak["move"]["san"] == "Bb5" and leak["move"]["games"] == 2
    assert leak["best_san"] == "Bc4" and leak["loss_cp"] == 200
    assert leak["severity"] == "gaffe" and leak["repertoire_move"] == "Bc4"
    assert leak["status"] == "fixed" and leak["repertoire_level"] == 2
    assert leak["line"][-1] in ("Nc6", "e5")
    assert leak["opening"] and leak["pv_san"] is None
    # Nothing to report for moves played once or at a high threshold.
    assert leaks.find_leaks(WHITE, min_games=3) == []
    assert leaks.find_leaks(WHITE, min_loss=40) == []


def test_leak_status():
    chosen = datetime(2026, 10, 2, tzinfo=UTC)
    bc4 = Choice("Bc4", "f1c4", chosen, 0)
    assert leaks.leak_status([], "f1b5", None) == ("open", None)
    # The leaking move itself in the repertoire fixes nothing.
    bb5 = Choice("Bb5", "f1b5", chosen, 0)
    assert leaks.leak_status([bb5], "f1b5", None) == ("open", None)
    assert leaks.leak_status([bc4], "f1b5", datetime(2026, 10, 1, tzinfo=UTC)) == ("fixed", bc4)
    assert leaks.leak_status([bc4], "f1b5", datetime(2026, 10, 3, tzinfo=UTC))[0] == "relapse"
    # One repertoire fixed it, another still plays it: not fixed.
    assert leaks.leak_status([bc4, bb5], "f1b5", None) == ("open", None)


def test_best_move_is_never_a_leak(sample_games):
    spanish = key_of("e4 e5 Nf3 Nc6")
    PositionEval.objects.create(key=spanish, depth=16, cp=30, best_uci="f1b5", best_san="Bb5")
    PositionEval.objects.create(key=key_of("e4 e5 Nf3 Nc6 Bb5"), depth=16, cp=400)
    assert leaks.find_leaks(WHITE) == []


def test_move_loss_handles_mate():
    before = PositionEval(key="k w", depth=1, cp=50)
    mated = PositionEval(key="k b", depth=1, mate=0)
    assert leaks.move_loss(before, mated)["loss"] == 0.0  # I delivered mate
    getting_mated = PositionEval(key="k b", depth=1, mate=2)
    assert leaks.move_loss(before, getting_mated)["loss"] > 50


def test_leaks_api(sample_games):
    status = client.get("/analysis/status").json()
    assert status["total"] > 0 and status["pending"] == status["total"]
    assert status["job"]["status"] == "idle" and status["depth"] == 16
    empty = client.get("/leaks", params={"color": "white"}).json()
    assert empty["total"] == 0 and empty["leaks"] == []

    spanish = key_of("e4 e5 Nf3 Nc6")
    PositionEval.objects.create(key=spanish, depth=16, cp=80, best_uci="f1c4", best_san="Bc4")
    PositionEval.objects.create(key=key_of("e4 e5 Nf3 Nc6 Bb5"), depth=16, cp=120)
    client.put(rep_url("white", "/entry"), json={"line": "e4 e5 Nf3 Nc6", "move": "Bc4"})
    data = client.get("/leaks", params={"color": "white"}).json()
    assert data["total"] == 1 and data["leaks"][0]["repertoire_move"] == "Bc4"
    # Chosen today, after every sample game: fixed.
    assert data["leaks"][0]["status"] == "fixed" and data["leaks"][0]["fixed_at"]
    assert data["counts"] == {"relapse": 0, "open": 0, "fixed": 1}
    # Chosen before the last game with Bb5 (3 October): a relapse.
    RepertoireEntry.objects.update(chosen_at=datetime(2026, 10, 2, tzinfo=UTC))
    data = client.get("/leaks", params={"color": "white"}).json()
    assert data["leaks"][0]["status"] == "relapse" and data["counts"]["relapse"] == 1
    assert client.get("/leaks", params={"color": "white", "min_games": 3}).json()["total"] == 0
    assert client.get("/leaks", params={"color": "white", "min_loss": 500}).status_code == 400


def test_evaluate_and_run_routes(sample_games, monkeypatch):
    engine = ScriptedEngine({key_of("e4"): {"cp": 35, "best_uci": "e7e5", "best_san": "e5"}})
    monkeypatch.setattr("analysis.engine.engine_service.analyse", engine.analyse)
    # Black is to move and is given +0.35: seen from White that is -0.35.
    data = client.post("/analysis/evaluate", json={"line": "e4", "depth": 12}).json()
    assert data == {
        "cp": -35, "mate": None, "depth": 12, "best_san": "e5", "best_uci": "e7e5", "pv_san": None,
    }  # fmt: skip
    assert client.post("/analysis/evaluate", json={"line": "e4 Ke2"}).status_code == 400
    assert client.post("/analysis/evaluate", json={"depth": 99}).status_code == 400

    monkeypatch.setattr("analysis.engine.stockfish_path", lambda: None)
    response = client.post("/analysis/run", json={})
    assert response.status_code == 503 and "Stockfish" in response.json()["detail"]
    assert client.get("/analysis/status").json()["engine_available"] is False


def test_leaks_across_repertoires(sample_games):
    from repertoire import services

    spanish = key_of("e4 e5 Nf3 Nc6")
    PositionEval.objects.create(key=spanish, depth=16, cp=80, best_uci="f1c4", best_san="Bc4")
    PositionEval.objects.create(key=key_of("e4 e5 Nf3 Nc6 Bb5"), depth=16, cp=120)
    main = services.get_repertoire("white")
    london = services.create_repertoire("Londres", "white")
    client.put(f"/repertoires/{london.id}/entry", json={"line": "", "move": "d4"})
    # No repertoire reaches the position yet: no target, the screen uses the active one.
    leak = client.get("/leaks", params={"color": "white"}).json()["leaks"][0]
    assert leak["status"] == "open" and leak["target_repertoire_id"] is None
    client.put(rep_url("white", "/entry"), json={"line": "e4 e5", "move": "Nf3"})
    leak = client.get("/leaks", params={"color": "white"}).json()["leaks"][0]
    assert leak["target_repertoire_id"] == main.id
    client.put(rep_url("white", "/entry"), json={"line": "e4 e5 Nf3 Nc6", "move": "Bc4"})
    leak = client.get("/leaks", params={"color": "white"}).json()["leaks"][0]
    assert leak["status"] == "fixed" and leak["fixed_in"] == "Blancs"
    # Another repertoire still playing Bb5 there keeps the leak open.
    client.put(f"/repertoires/{london.id}/entry", json={"line": "e4 e5 Nf3 Nc6", "move": "Bb5"})
    leak = client.get("/leaks", params={"color": "white"}).json()["leaks"][0]
    assert leak["status"] == "open" and leak["still_in"] == ["Londres"]
