"""Incremental import of my games from chess.com and Lichess."""

import logging
from datetime import UTC, datetime

from django.db import transaction
from django.utils import timezone

from jobs import services as jobs

from .ingest import ingest, my_usernames
from .models import SiteAccount
from .sources import ChesscomClient, LichessClient

logger = logging.getLogger(__name__)

PLATFORMS = ("chesscom", "lichess")
PLATFORM_LABELS = {"chesscom": "chess.com", "lichess": "Lichess"}
LICHESS_BATCH = 100  # games between two saves of where the download stands


def _months_ago(months: int, now: datetime | None = None) -> str:
    """ "YYYY/MM" of the month `months` months before now."""
    now = now or timezone.now()
    index = now.year * 12 + (now.month - 1) - months
    return f"{index // 12:04d}/{index % 12 + 1:02d}"


def sync_chesscom(
    account: SiteAccount,
    state: jobs.JobState,
    client: ChesscomClient | None = None,
    months: int | None = None,
) -> list[int]:
    """Fetch the archives not seen yet. Returns the ids of the new games.

    The month of the last sync is always fetched again: it was still filling up when we
    read it.
    """
    client = client or ChesscomClient()
    usernames = my_usernames()
    archives = client.archives(account.username)
    start = account.sync_cursor
    if not start and months:
        start = _months_ago(months)
    if start:
        archives = [a for a in archives if a[0] >= start]
    state.total += len(archives)
    new_ids: list[int] = []
    for month, url in archives:
        if state.stop_requested:
            break
        state.message = f"chess.com : {month.replace('/', '-')}"
        # A month is stored whole or not at all, with the mark that says it was read.
        with transaction.atomic():
            month_ids = [
                game.id for raw in client.games(url) if (game := ingest(raw, usernames)) is not None
            ]
            account.sync_cursor = month
            account.last_synced_at = timezone.now()
            account.save(update_fields=["sync_cursor", "last_synced_at"])
        new_ids += month_ids
        state.done += 1
        state.result["chesscom"] = len(new_ids)
    return new_ids


def sync_lichess(
    account: SiteAccount,
    state: jobs.JobState,
    client: LichessClient | None = None,
    months: int | None = None,
) -> list[int]:
    """Stream the games created since the last sync, oldest first."""
    client = client or LichessClient()
    usernames = my_usernames()
    since = int(account.sync_cursor) if account.sync_cursor else None
    if since is None and months:
        year, month = _months_ago(months).split("/")
        since = int(datetime(int(year), int(month), 1, tzinfo=UTC).timestamp() * 1000)
    new_ids: list[int] = []
    seen = 0
    state.message = "Lichess : téléchargement…"
    try:
        for raw, created_ms in client.games(account.username, since):
            seen += 1
            game = ingest(raw, usernames)
            if game is not None:
                new_ids.append(game.id)
            if created_ms:
                account.sync_cursor = str(created_ms)
            if seen % LICHESS_BATCH == 0:
                account.save(update_fields=["sync_cursor"])
                state.message = f"Lichess : {seen} parties lues"
                state.result["lichess"] = len(new_ids)
                if state.stop_requested:
                    break
    finally:
        # Whatever was read is stored: the next sync resumes after it, even when the
        # download broke off.
        account.save(update_fields=["sync_cursor"])
        state.result["lichess"] = len(new_ids)
    account.last_synced_at = timezone.now()
    account.save(update_fields=["last_synced_at"])
    return new_ids


def run_sync(state: jobs.JobState, platforms: list[str], months: int | None) -> None:
    """Sync the requested platforms, then check the new games against the repertoire so
    that the moves I got wrong come back in training."""
    from repertoire.coverage import flag_deviations

    new_ids: list[int] = []
    errors: list[str] = []
    for platform in platforms:
        account = SiteAccount.objects.filter(pk=platform).first()
        if account is None:
            continue
        try:
            if platform == "chesscom":
                new_ids += sync_chesscom(account, state, months=months)
            else:
                new_ids += sync_lichess(account, state, months=months)
        except Exception as exc:  # noqa: BLE001 - one site failing must not hide the other
            logger.warning("Sync %s failed: %s", platform, exc)
            errors.append(f"{PLATFORM_LABELS[platform]} : {exc}")
    state.result["imported"] = len(new_ids)
    state.result["deviations"] = flag_deviations(new_ids) if new_ids else 0
    if new_ids:
        _scan_for_tactics(state)
    if errors:
        state.result["errors"] = errors
        if not new_ids:
            raise RuntimeError(" ; ".join(errors))
    state.message = f"{len(new_ids)} nouvelle(s) partie(s)"


def _scan_for_tactics(state: jobs.JobState) -> None:
    """The new games are scanned for missed tactics in the background."""
    from tactics.scan import scan_new_games

    try:
        state.result["tactics_scan"] = scan_new_games()
    except Exception as exc:  # noqa: BLE001 - the sync itself went fine
        logger.warning("Tactics scan not started: %s", exc)


def start_sync(platforms: list[str] | None = None, months: int | None = None) -> tuple[dict, bool]:
    """Launch the sync in the background."""
    wanted = [p for p in (platforms or PLATFORMS) if p in PLATFORMS]
    return jobs.start("sync", lambda state: run_sync(state, wanted, months))
