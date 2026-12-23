"""The scan of my games for missed tactics, with a scripted engine, and its routes."""

import chess
import pytest

from analysis.engine import EngineService, stockfish_path
from config.api import api
from config.testing import LoggedInClient
from games.chess_utils import board_from, position_key
from games.ingest import import_pgn_text
from games.models import Game
from games.testing import pgn
from jobs.services import JobState
from tactics import scan
from tactics.models import GameScan, MissedTactic

client = LoggedInClient(api)

# White (me) misses 4. Qxf7# and plays 4. d3.
MISSED_MATE = "1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. d3 a6"


class ScriptedEngine:
    """+0.2 for the mover everywhere, unless scripted for a position."""

    def __init__(self, script: dict[str, dict] | None = None):
        self.script = script or {}
        self.calls = 0

    def analyse(self, board: chess.Board, depth: int | None = None) -> dict:
        self.calls += 1
        base = {"cp": 20, "mate": None, "best_uci": None, "pv_uci": "", "depth": depth}
        return {**base, **self.script.get(position_key(board), {})}


def mate_engine() -> ScriptedEngine:
    key = position_key(board_from("e4 e5 Bc4 Nc6 Qh5 Nf6")[0])
    return ScriptedEngine({key: {"cp": None, "mate": 1, "best_uci": "h5f7", "pv_uci": "h5f7"}})


@pytest.fixture
def my_games(sample_games):
    """The sample games, plus a blitz game with a missed mate and a bullet game."""
    import_pgn_text(
        pgn("me", "eve", "1-0", MISSED_MATE, date="2026.11.05", time_control="300")
        + pgn("me", "fay", "1-0", MISSED_MATE, date="2026.11.06", time_control="60")
    )


def test_bullet_is_left_out(my_games):
    assert Game.objects.count() == 6
    assert scan.eligible_games().count() == 5
    assert not scan.eligible_games().filter(time_class="bullet").exists()


def test_run_scan_finds_the_missed_mate_and_resumes(my_games):
    engine = mate_engine()
    state = JobState(kind=scan.KIND)
    assert scan.run_scan(state, engine=engine, depth=10) == 5
    assert (state.done, state.total, state.result["missed"]) == (5, 5, 1)
    missed = MissedTactic.objects.get()
    assert (missed.game.opponent, missed.played_san, missed.best_san) == ("eve", "d3", "Qxf7#")
    scanned = GameScan.objects.get(game=missed.game)
    assert scanned.depth == 10 and len(scanned.evals) == 9
    # The positions shared by the games are asked once.
    assert engine.calls < sum(len(g.moves_san.split()) + 1 for g in scan.eligible_games())
    # Nothing left: a second run scans nothing.
    assert scan.run_scan(JobState(kind=scan.KIND), engine=engine) == 0


def test_a_stopped_scan_keeps_what_it_did(my_games):
    state = JobState(kind=scan.KIND)
    state._stop.set()
    assert scan.run_scan(state, engine=mate_engine()) == 0
    assert GameScan.objects.count() == 0


def test_rebuild_finds_the_same_tactics_without_engine(my_games):
    scan.run_scan(JobState(kind=scan.KIND), engine=mate_engine())
    MissedTactic.objects.all().delete()
    assert scan.rebuild_missed() == 1


def test_status_and_missed_routes(my_games):
    scan.run_scan(JobState(kind=scan.KIND), engine=mate_engine())
    status = client.get("/tactics/status").json()
    assert (status["eligible"], status["scanned"], status["pending"], status["missed"]) == (
        5,
        5,
        0,
        1,
    )
    data = client.get("/tactics/missed").json()
    assert data["total"] == 1
    item = data["items"][0]
    assert (item["move_number"], item["played_san"], item["best_san"], item["my_color"]) == (
        4,
        "d3",
        "Qxf7#",
        "white",
    )
    assert item["best"] == {"cp": None, "mate": 1} and item["game"]["opponent"] == "eve"
    assert item["game"]["time_class"] == "blitz"
    assert client.get("/tactics/missed", params={"color": "black"}).json()["total"] == 0
    assert client.get("/tactics/missed", params={"time_class": "rapid"}).json()["total"] == 0
    assert client.get("/tactics/missed", params={"sort": "recent", "limit": 1}).json()["total"] == 1
    assert client.get("/tactics/missed", params={"time_class": "bullet"}).status_code == 400


def test_scan_route_needs_the_engine(my_games, monkeypatch):
    monkeypatch.setattr("analysis.engine.stockfish_path", lambda: None)
    response = client.post("/tactics/scan")
    assert response.status_code == 503 and "Stockfish" in response.json()["detail"]
    assert client.get("/tactics/status").json()["engine_available"] is False


def test_new_games_are_scanned_after_a_sync_unless_a_backlog_waits(my_games, settings, monkeypatch):
    started = []
    monkeypatch.setattr(scan, "start_scan", lambda: (started.append(1), ({}, True))[1])
    monkeypatch.setattr("analysis.engine.stockfish_path", lambda: "/usr/bin/stockfish")
    settings.TACTICS_AUTO_SCAN_MAX = 3
    assert scan.scan_new_games() is False  # five games waiting: started by hand
    settings.TACTICS_AUTO_SCAN_MAX = 10
    assert scan.scan_new_games() is True and started == [1]
    settings.TACTICS_AUTO_SCAN_MAX = 0
    assert scan.scan_new_games() is False


needs_engine = pytest.mark.skipif(stockfish_path() is None, reason="Stockfish is not installed")


@needs_engine
def test_the_real_engine_sees_the_missed_mate(my_games):
    game = Game.objects.get(opponent="eve")
    engine = EngineService(threads=1, hash_mb=16)
    try:
        [missed] = scan.scan_game(game, engine, depth=8)
    finally:
        engine.close()
    assert (missed.ply, missed.best_san, missed.best_mate) == (6, "Qxf7#", 1)
