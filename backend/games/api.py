"""Routes for my accounts on the playing sites, the sync and the imported games."""

from django.http import HttpRequest
from ninja import Query, Router, Status
from ninja.errors import HttpError

from jobs import services as jobs
from repertoire.coverage import flag_deviations

from . import sync, tree
from .ingest import import_pgn_text
from .models import Game, SiteAccount
from .schemas import AccountsIn, Color, SyncIn

router = Router()


def pgn_text(request: HttpRequest) -> str:
    """The PGN sent as the raw request body."""
    raw = request.body
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        # PGN exports from older tools are frequently latin-1.
        text = raw.decode("latin-1")
    if not text.strip():
        raise HttpError(400, "Le PGN est vide.")
    return text


def _accounts() -> dict:
    out: dict[str, dict | None] = dict.fromkeys(sync.PLATFORMS)
    for account in SiteAccount.objects.all():
        out[account.platform] = {
            "username": account.username,
            "last_synced_at": (
                account.last_synced_at.isoformat() if account.last_synced_at else None
            ),
        }
    return out


@router.get("/accounts", summary="My usernames on chess.com and Lichess")
def get_accounts(request: HttpRequest):
    return _accounts()


@router.put("/accounts", summary="Set or clear my usernames")
def set_accounts(request: HttpRequest, payload: AccountsIn):
    """Changing a username restarts its sync from scratch."""
    for platform in sync.PLATFORMS:
        if platform not in payload.model_fields_set:
            continue
        username = (getattr(payload, platform) or "").strip()
        account = SiteAccount.objects.filter(pk=platform).first()
        if not username:
            if account is not None:
                account.delete()
        elif account is None:
            SiteAccount.objects.create(platform=platform, username=username[:100])
        elif account.username.lower() != username.lower():
            account.username = username[:100]
            account.sync_cursor = ""
            account.last_synced_at = None
            account.save()
    return _accounts()


@router.post("/sync", summary="Start importing my new games")
def start_sync(request: HttpRequest, payload: SyncIn):
    wanted = payload.platforms or list(sync.PLATFORMS)
    if not SiteAccount.objects.filter(pk__in=wanted).exists():
        raise HttpError(400, "Renseignez d'abord un nom d'utilisateur chess.com ou Lichess.")
    state, _started = sync.start_sync(wanted, payload.months)
    return state


@router.get("/sync/status", summary="Progress of the sync")
def sync_status(request: HttpRequest):
    return jobs.get("sync")


@router.post("/sync/stop", summary="Ask the sync to stop")
def stop_sync(request: HttpRequest):
    return jobs.request_stop("sync")


@router.get("/games/summary", summary="Counts of imported games")
def games_summary(request: HttpRequest):
    return tree.totals()


@router.get("/games", summary="My most recent games")
def list_games(
    request: HttpRequest,
    color: Color | None = None,
    limit: int = Query(30, ge=1, le=200),
):
    games = Game.objects.all()
    if color:
        games = games.filter(my_color=color)
    return [tree.game_summary(g) for g in games.order_by(tree.NEWEST_FIRST, "-id")[:limit]]


@router.post("/games/upload-pgn", response={201: dict}, summary="Import a PGN file")
def upload_pgn(request: HttpRequest, player: str | None = None):
    """Import the games of a PGN sent as the raw request body.

    `player` is my name in this file, when it is not one of my site usernames.
    """
    counts = import_pgn_text(pgn_text(request), player)
    if counts["found"] == 0:
        raise HttpError(400, "Aucune partie lisible dans ce PGN.")
    counts["deviations"] = flag_deviations(counts.pop("ids"))
    return Status(201, counts)
