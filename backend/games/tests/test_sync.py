"""Site clients and incremental synchronisation, with fake transports."""

import json
from datetime import UTC, datetime

import chess
import httpx
import pytest

from games import sync
from games.models import Game, SiteAccount
from games.sources import ChesscomClient, LichessClient, SourceError, chesscom_game, lichess_game
from games.testing import pgn
from jobs.services import JobState
from repertoire import services as repertoire
from repertoire.models import RepertoireEntry


def test_chesscom_game_conversion():
    item = {
        "url": "https://www.chess.com/game/live/1",
        "uuid": "u-1",
        "rules": "chess",
        "time_class": "blitz",
        "rated": True,
        "end_time": 1760000000,
        "white": {"username": "Me", "rating": 1510},
        "black": {"username": "Opp", "rating": 1490},
        "pgn": pgn("Me", "Opp", "1-0", "1. e4 {[%clk 0:02:59]} e5 {[%clk 0:02:58]} 2. Nf3"),
    }
    raw = chesscom_game(item)
    assert raw.platform == "chesscom" and raw.external_id == "u-1"
    assert raw.moves == ["e4", "e5", "Nf3"]
    assert (raw.white_elo, raw.time_class, raw.rated) == (1510, "blitz", True)
    assert raw.played_at == datetime(2025, 10, 9, 8, 53, 20, tzinfo=UTC)
    assert chesscom_game({**item, "rules": "chess960"}) is None


def test_lichess_game_conversion():
    item = {
        "id": "abcd1234",
        "rated": True,
        "variant": "standard",
        "speed": "rapid",
        "createdAt": 1760000000000,
        "status": "resign",
        "winner": "black",
        "players": {
            "white": {"user": {"name": "Opp"}, "rating": 1600},
            "black": {"user": {"name": "Me"}, "rating": 1650},
        },
        "moves": "d4 d5 c4",
    }
    raw = lichess_game(item)
    assert (raw.result, raw.black, raw.black_elo, raw.time_class) == ("0-1", "Me", 1650, "rapid")
    assert raw.url == "https://lichess.org/abcd1234"
    assert raw.played_at.tzinfo is UTC
    assert lichess_game({**item, "variant": "chess960"}) is None
    assert lichess_game({**item, "winner": None, "status": "draw"}).result == "1/2-1/2"
    assert lichess_game({**item, "winner": None, "status": "aborted"}).result == "*"


class FakeChesscom:
    def __init__(self, months: dict[str, list]):
        self.months = months
        self.fetched: list[str] = []

    def archives(self, username):
        return [(m, m) for m in sorted(self.months)]

    def games(self, url):
        self.fetched.append(url)
        yield from (chesscom_game(g) for g in self.months[url])


def _cc(uid: str, moves: str = "1. e4 e5") -> dict:
    return {
        "uuid": uid,
        "url": f"https://chess.com/{uid}",
        "rules": "chess",
        "time_class": "rapid",
        "white": {"username": "me", "rating": 1500},
        "black": {"username": "x", "rating": 1500},
        "pgn": pgn("me", "x", "1-0", moves),
    }


@pytest.mark.django_db
def test_chesscom_sync_is_incremental():
    account = SiteAccount.objects.create(platform="chesscom", username="me")
    client = FakeChesscom({"2026/09": [_cc("a")], "2026/10": [_cc("b")]})
    state = JobState(kind="sync")

    assert len(sync.sync_chesscom(account, state, client)) == 2
    account.refresh_from_db()
    assert account.sync_cursor == "2026/10" and account.last_synced_at is not None

    # Next sync: only the last month is read again, and only new games are stored.
    client.months["2026/10"].append(_cc("c"))
    client.months["2026/11"] = [_cc("d")]
    client.fetched.clear()
    assert len(sync.sync_chesscom(account, state, client)) == 2
    assert client.fetched == ["2026/10", "2026/11"]
    assert Game.objects.count() == 4


@pytest.mark.django_db
def test_first_sync_can_be_limited_in_months(monkeypatch):
    account = SiteAccount.objects.create(platform="chesscom", username="me")
    monkeypatch.setattr(sync, "_months_ago", lambda months, now=None: "2026/10")
    client = FakeChesscom({"2025/01": [_cc("old")], "2026/10": [_cc("new")]})
    sync.sync_chesscom(account, JobState(kind="sync"), client, months=1)
    assert client.fetched == ["2026/10"]


@pytest.mark.django_db
def test_a_month_that_fails_is_not_marked_as_read():
    """The archive of October breaks halfway: nothing of it stays, September does."""

    class Broken(FakeChesscom):
        def games(self, url):
            yield from super().games(url)
            if url == "2026/10":
                raise RuntimeError("coupure")

    account = SiteAccount.objects.create(platform="chesscom", username="me")
    client = Broken({"2026/09": [_cc("a")], "2026/10": [_cc("b")]})
    with pytest.raises(RuntimeError):
        sync.sync_chesscom(account, JobState(kind="sync"), client)
    account.refresh_from_db()
    assert account.sync_cursor == "2026/09"
    assert list(Game.objects.values_list("external_id", flat=True)) == ["a"]


@pytest.mark.django_db
def test_sync_stops_between_two_months():
    account = SiteAccount.objects.create(platform="chesscom", username="me")
    client = FakeChesscom({"2026/09": [_cc("a")], "2026/10": [_cc("b")]})
    state = JobState(kind="sync")
    state._stop.set()
    assert sync.sync_chesscom(account, state, client) == []
    assert client.fetched == []


class FakeLichess:
    def __init__(self, items):
        self.items = items
        self.since = None

    def games(self, username, since_ms=None):
        self.since = since_ms
        for item in self.items:
            if since_ms is None or item["createdAt"] > since_ms:
                yield lichess_game(item), item["createdAt"]


def _li(gid: str, created: int) -> dict:
    return {
        "id": gid,
        "variant": "standard",
        "speed": "blitz",
        "createdAt": created,
        "status": "mate",
        "winner": "white",
        "moves": "e4 e5 Qh5",
        "players": {
            "white": {"user": {"name": "me"}, "rating": 1500},
            "black": {"user": {"name": "x"}, "rating": 1500},
        },
    }


@pytest.mark.django_db
def test_lichess_sync_resumes_after_the_last_game():
    account = SiteAccount.objects.create(platform="lichess", username="me")
    client = FakeLichess([_li("g1", 1000), _li("g2", 2000)])
    state = JobState(kind="sync")
    assert len(sync.sync_lichess(account, state, client)) == 2
    account.refresh_from_db()
    assert account.sync_cursor == "2000"

    client.items.append(_li("g3", 3000))
    assert len(sync.sync_lichess(account, state, client)) == 1
    assert client.since == 2000
    assert Game.objects.get(external_id="g3").my_result == "win"


@pytest.mark.django_db
def test_a_broken_lichess_download_keeps_what_was_read():
    class Broken(FakeLichess):
        def games(self, username, since_ms=None):
            yield from super().games(username, since_ms)
            raise SourceError("coupure")

    account = SiteAccount.objects.create(platform="lichess", username="me")
    with pytest.raises(SourceError):
        sync.sync_lichess(account, JobState(kind="sync"), Broken([_li("g1", 1000)]))
    account.refresh_from_db()
    assert account.sync_cursor == "1000" and account.last_synced_at is None
    assert Game.objects.count() == 1


def test_months_ago():
    assert sync._months_ago(1, datetime(2026, 1, 15)) == "2025/12"
    assert sync._months_ago(12, datetime(2026, 11, 18)) == "2025/11"


@pytest.mark.django_db
def test_run_sync_sends_missed_moves_back_to_training(monkeypatch):
    """A new game where I left my repertoire resets the move I got wrong."""
    SiteAccount.objects.create(platform="chesscom", username="me")
    entry, _ = repertoire.upsert_entry("white", chess.Board(), [], "d4")
    RepertoireEntry.objects.filter(pk=entry.pk).update(srs_level=5)
    client = FakeChesscom({"2026/10": [_cc("a")]})  # I play 1. e4
    real = sync.sync_chesscom
    monkeypatch.setattr(
        sync, "sync_chesscom", lambda acc, state, months=None: real(acc, state, client)
    )
    state = JobState(kind="sync")
    # No Lichess account: that platform is skipped without a word.
    sync.run_sync(state, ["chesscom", "lichess"], None)
    # The tactics scan is off in the tests.
    expected = {"chesscom": 1, "imported": 1, "deviations": 1, "tactics_scan": False}
    assert state.result == expected
    assert state.message == "1 nouvelle(s) partie(s)"
    entry.refresh_from_db()
    assert entry.srs_level == 0 and entry.lapses == 1


@pytest.mark.django_db
def test_run_sync_reports_a_site_that_fails(monkeypatch):
    SiteAccount.objects.create(platform="chesscom", username="me")

    def boom(account, state, months=None):
        raise SourceError("Joueur chess.com introuvable.")

    monkeypatch.setattr(sync, "sync_chesscom", boom)
    with pytest.raises(RuntimeError, match="chess.com : Joueur chess.com introuvable."):
        sync.run_sync(JobState(kind="sync"), ["chesscom"], None)


# --- The real clients, against a scripted HTTP transport ------------------------


def test_chesscom_client_reads_archives_and_identifies_itself(settings):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/games/archives"):
            base = "https://api.chess.com/pub/player/me/games"
            return httpx.Response(200, json={"archives": [f"{base}/2026/10", f"{base}/2026/09"]})
        return httpx.Response(200, json={"games": [_cc("a"), {**_cc("v"), "rules": "chess960"}]})

    client = ChesscomClient(transport=httpx.MockTransport(handler))
    archives = client.archives(" Me ")
    assert [month for month, _ in archives] == ["2026/09", "2026/10"]
    assert seen[0].url.path == "/pub/player/me/games/archives"
    assert seen[0].headers["User-Agent"] == settings.HTTP_USER_AGENT
    assert [g.external_id for g in client.games(archives[0][1])] == ["a"]


@pytest.mark.parametrize(
    ("status", "message"), [(404, "introuvable"), (403, "a répondu 403"), (500, "a répondu 500")]
)
def test_chesscom_client_errors_are_readable(status, message):
    client = ChesscomClient(transport=httpx.MockTransport(lambda r: httpx.Response(status)))
    with pytest.raises(SourceError, match=message):
        client.archives("me")


def test_chesscom_client_network_failure_is_a_source_error():
    def handler(request):
        raise httpx.ConnectError("no route")

    with pytest.raises(SourceError, match="injoignable"):
        ChesscomClient(transport=httpx.MockTransport(handler)).archives("me")


def test_lichess_client_streams_games_after_the_cursor(settings):
    settings.LICHESS_TOKEN = "lip_test"
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        lines = [
            json.dumps(_li("g1", 1000)),
            "",
            json.dumps({**_li("v", 1500), "variant": "atomic"}),
        ]
        return httpx.Response(200, text="\n".join(lines) + "\n")

    client = LichessClient(transport=httpx.MockTransport(handler))
    games = list(client.games("Me", since_ms=999))
    assert [(raw.external_id, created) for raw, created in games] == [("g1", 1000)]
    request = seen[0]
    assert request.url.path == "/api/games/user/Me"
    assert dict(request.url.params) == {"moves": "true", "sort": "dateAsc", "since": "1000"}
    assert request.headers["Accept"] == "application/x-ndjson"
    assert request.headers["Authorization"] == "Bearer lip_test"


@pytest.mark.parametrize(("status", "message"), [(404, "introuvable"), (429, "patienter")])
def test_lichess_client_errors_are_readable(status, message):
    client = LichessClient(transport=httpx.MockTransport(lambda r: httpx.Response(status)))
    with pytest.raises(SourceError, match=message):
        list(client.games("me"))


def test_lichess_client_without_token_sends_no_authorization(settings):
    settings.LICHESS_TOKEN = ""
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, text="")

    assert list(LichessClient(transport=httpx.MockTransport(handler)).games("me")) == []
    assert "Authorization" not in seen[0].headers
