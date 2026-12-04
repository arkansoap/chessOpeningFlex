"""The Lichess opening explorer, against a scripted HTTP transport."""

from datetime import timedelta

import httpx
import pytest
from django.utils import timezone

from config.api import api
from config.testing import LoggedInClient
from explorer import lichess
from explorer.models import ExplorerCache

client = LoggedInClient(api)
FEN = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
ANSWER = {
    "white": 60,
    "draws": 10,
    "black": 30,
    "moves": [
        {"san": "c5", "uci": "c7c5", "white": 20, "draws": 5, "black": 15, "averageRating": 1650}
    ],
}


def test_bands_around():
    assert lichess.bands_around(1500) == "1400,1600"
    assert lichess.bands_around(900) == "0,1000"
    assert lichess.bands_around(3000) == "2500"


@pytest.mark.django_db
def test_fetch_asks_lichess_once_then_reads_the_cache(settings):
    settings.LICHESS_TOKEN = "lip_test"
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=ANSWER)

    transport = httpx.MockTransport(handler)
    data = lichess.fetch(FEN, "1400,1600", transport=transport)
    assert data["games"] == 100 and data["moves"][0] == {
        "san": "c5", "uci": "c7c5", "games": 40, "white": 20, "draws": 5, "black": 15,
        "average_rating": 1650,
    }  # fmt: skip
    assert seen[0].headers["Authorization"] == "Bearer lip_test"
    assert seen[0].url.params["fen"] == FEN and seen[0].url.params["ratings"] == "1400,1600"

    assert lichess.fetch(FEN, "1400,1600", transport=transport) == data
    assert len(seen) == 1
    # Other ratings are another question; an old answer is asked again.
    lichess.fetch(FEN, "1600,1800", transport=transport)
    ExplorerCache.objects.update(fetched_at=timezone.now() - lichess.CACHE_TTL - timedelta(1))
    lichess.fetch(FEN, "1400,1600", transport=transport)
    assert len(seen) == 3 and ExplorerCache.objects.count() == 2


@pytest.mark.django_db
@pytest.mark.parametrize(("status", "message"), [(401, "refusé"), (429, "patienter"), (500, "500")])
def test_fetch_errors_are_readable(settings, status, message):
    settings.LICHESS_TOKEN = "lip_test"
    transport = httpx.MockTransport(lambda r: httpx.Response(status))
    with pytest.raises(lichess.ExplorerUnavailable, match=message):
        lichess.fetch(FEN, "1400,1600", transport=transport)
    assert not ExplorerCache.objects.exists()


@pytest.mark.django_db
def test_route_without_token_says_so(settings):
    settings.LICHESS_TOKEN = ""
    data = client.get("/explorer/lichess", params={"line": "e4"}).json()
    assert data == {"available": False, "reason": "Aucun jeton Lichess configuré sur le serveur."}


@pytest.mark.django_db
def test_route_serves_the_statistics(settings, monkeypatch):
    settings.LICHESS_TOKEN = "lip_test"
    asked = []
    monkeypatch.setattr(
        lichess, "fetch", lambda fen, ratings: asked.append((fen, ratings)) or {"games": 3}
    )
    data = client.get("/explorer/lichess", params={"line": "e4", "rating": 1500}).json()
    assert data == {"available": True, "games": 3}
    assert asked == [(FEN, "1400,1600")]
    assert client.get("/explorer/lichess", params={"line": "e4 Ke2"}).status_code == 400
