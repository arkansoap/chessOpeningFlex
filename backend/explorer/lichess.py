"""What other players choose in a position: the Lichess opening explorer.

Since early 2026 the explorer requires an authenticated request, so this only works when
`LICHESS_TOKEN` is configured. Answers are cached for a month: opening statistics move
slowly and the explorer asks for one request at a time.
"""

import hashlib
from datetime import timedelta

import httpx
from django.conf import settings
from django.utils import timezone

from .models import ExplorerCache

CACHE_TTL = timedelta(days=30)
DEFAULT_SPEEDS = "blitz,rapid,classical"
RATING_BANDS = (0, 1000, 1200, 1400, 1600, 1800, 2000, 2200, 2500)


class ExplorerUnavailable(RuntimeError):
    """Raised when the explorer cannot be queried."""


def is_configured() -> bool:
    return bool(settings.LICHESS_TOKEN)


def bands_around(rating: int) -> str:
    """The rating band containing `rating` and the one above it."""
    lower = max(b for b in RATING_BANDS if b <= max(rating, 0))
    index = RATING_BANDS.index(lower)
    return ",".join(str(b) for b in RATING_BANDS[index : index + 2])


def fetch(
    fen: str,
    ratings: str,
    speeds: str = DEFAULT_SPEEDS,
    transport: httpx.BaseTransport | None = None,
) -> dict:
    """Statistics of Lichess games for a position, by move."""
    if not is_configured():
        raise ExplorerUnavailable("Aucun jeton Lichess configuré (LICHESS_TOKEN).")
    cache_key = hashlib.sha1(f"{fen}|{ratings}|{speeds}".encode()).hexdigest()
    cached = ExplorerCache.objects.filter(cache_key=cache_key).first()
    if cached is not None and cached.fetched_at > timezone.now() - CACHE_TTL:
        return cached.payload
    try:
        resp = httpx.Client(transport=transport, timeout=20, follow_redirects=True).get(
            f"{settings.LICHESS_EXPLORER_BASE.rstrip('/')}/lichess",
            params={
                "variant": "standard",
                "fen": fen,
                "ratings": ratings,
                "speeds": speeds,
                "moves": 12,
                "topGames": 0,
                "recentGames": 0,
            },
            headers={
                "Authorization": f"Bearer {settings.LICHESS_TOKEN}",
                "User-Agent": settings.HTTP_USER_AGENT,
            },
        )
    except httpx.HTTPError as exc:
        raise ExplorerUnavailable(f"Explorateur Lichess injoignable : {exc}") from exc
    if resp.status_code == 401:
        raise ExplorerUnavailable("Jeton Lichess refusé.")
    if resp.status_code == 429:
        raise ExplorerUnavailable("Lichess demande de patienter une minute.")
    if resp.status_code >= 400:
        raise ExplorerUnavailable(f"Lichess a répondu {resp.status_code}.")
    data = resp.json()
    total = data.get("white", 0) + data.get("draws", 0) + data.get("black", 0)
    payload = {
        "ratings": ratings,
        "speeds": speeds,
        "games": total,
        "white": data.get("white", 0),
        "draws": data.get("draws", 0),
        "black": data.get("black", 0),
        "moves": [
            {
                "san": m["san"],
                "uci": m["uci"],
                "games": m["white"] + m["draws"] + m["black"],
                "white": m["white"],
                "draws": m["draws"],
                "black": m["black"],
                "average_rating": m.get("averageRating"),
            }
            for m in data.get("moves", [])
        ],
    }
    ExplorerCache.objects.update_or_create(
        cache_key=cache_key, defaults={"payload": payload, "fetched_at": timezone.now()}
    )
    return payload
