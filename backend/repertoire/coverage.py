"""Checking my games against my repertoire.

Each game is followed from the start. On my moves the repertoire is looked up: a
different move than the one I chose is a *deviation* (I forgot my line), a position with
no chosen move is a *gap* (the repertoire stops there, usually after an opponent's move
I have not prepared).
"""

from collections import Counter
from dataclasses import dataclass, field

from django.db.models import Q
from django.utils import timezone

from games import openings
from games.models import COLORS, Game, GamePly
from games.tree import NEWEST_FIRST, GameFilters, game_summary

from .models import RepertoireEntry
from .services import entries_by_key, get_repertoire


@dataclass
class GameReport:
    game_id: int
    status: str  # "covered" | "deviation" | "gap"
    ply: int = 0  # ply of the event
    line: list[str] = field(default_factory=list)  # moves before the event
    key: str | None = None
    played: str | None = None
    expected: str | None = None
    entry_id: int | None = None
    followed: int = 0  # how many of my moves matched the repertoire


def _load_plies(color: str, which: Q) -> dict[int, list[tuple]]:
    """Indexed plies of my games of one colour; `which` is a condition on `GamePly`."""
    rows = (
        GamePly.objects.filter(which, game__my_color=color)
        .order_by("game_id", "ply")
        .values_list("game_id", "ply", "key_before", "san", "uci")
    )
    games: dict[int, list[tuple]] = {}
    for game_id, ply, key, san, uci in rows:
        games.setdefault(game_id, []).append((ply, key, san, uci))
    return games


def check_game(
    color: str, plies: list[tuple], entries: dict[str, RepertoireEntry], game_id: int
) -> GameReport:
    my_parity = 0 if color == "white" else 1
    line: list[str] = []
    followed = 0
    for ply, key, san, uci in plies:
        if ply % 2 == my_parity:
            entry = entries.get(key)
            if entry is None:
                return GameReport(game_id, "gap", ply, line, key, played=san, followed=followed)
            if entry.move_uci != uci:
                return GameReport(
                    game_id,
                    "deviation",
                    ply,
                    line,
                    key,
                    played=san,
                    expected=entry.move_san,
                    entry_id=entry.id,
                    followed=followed,
                )
            followed += 1
        line = line + [san]
    return GameReport(game_id, "covered", len(plies), line, followed=followed)


def check_games(color: str, which: Q | None = None) -> list[GameReport]:
    entries = entries_by_key(get_repertoire(color))
    plies = _load_plies(color, which if which is not None else Q())
    return [check_game(color, game_plies, entries, gid) for gid, game_plies in plies.items()]


def coverage(filters: GameFilters) -> dict:
    """How far my repertoire carries me, and where it stops most often."""
    reports = check_games(filters.color, filters.q("game__"))
    played_at = dict(Game.objects.filter(filters.q()).values_list("id", "played_at"))
    total = len(reports)
    by_status = Counter(r.status for r in reports)

    gaps: dict[str, dict] = {}
    deviations: dict[int, dict] = {}
    for report in reports:
        when = played_at.get(report.game_id)
        if report.status == "gap":
            bucket = gaps.setdefault(
                report.key,
                {
                    "key": report.key,
                    "line": report.line,
                    "games": 0,
                    "played": Counter(),
                    "last_played": None,
                },
            )
        elif report.status == "deviation":
            bucket = deviations.setdefault(
                report.entry_id,
                {
                    "entry_id": report.entry_id,
                    "key": report.key,
                    "line": report.line,
                    "expected": report.expected,
                    "games": 0,
                    "played": Counter(),
                    "last_played": None,
                },
            )
        else:
            continue
        bucket["games"] += 1
        bucket["played"][report.played] += 1
        if when and (bucket["last_played"] is None or when > bucket["last_played"]):
            bucket["last_played"] = when

    def finish(bucket: dict) -> dict:
        opening = openings.classify_line(bucket["line"])
        return {
            **bucket,
            "opening": opening.name if opening else None,
            "played": [{"san": san, "games": n} for san, n in bucket["played"].most_common(4)],
            "last_played": bucket["last_played"].isoformat() if bucket["last_played"] else None,
        }

    return {
        "color": filters.color,
        "games": total,
        "covered": by_status.get("covered", 0),
        "with_deviation": by_status.get("deviation", 0),
        "with_gap": by_status.get("gap", 0),
        # Average number of my own moves played "by the book" per game.
        "average_followed": round(sum(r.followed for r in reports) / total, 1) if total else 0.0,
        "gaps": sorted((finish(g) for g in gaps.values()), key=lambda g: -g["games"]),
        "deviations": sorted((finish(d) for d in deviations.values()), key=lambda d: -d["games"]),
    }


def review(color: str, limit: int = 30) -> list[dict]:
    """My most recent games, each with the point where it left the repertoire."""
    games = list(Game.objects.filter(my_color=color).order_by(NEWEST_FIRST, "-id")[:limit])
    if not games:
        return []
    reports = {r.game_id: r for r in check_games(color, Q(game_id__in=[g.id for g in games]))}
    out = []
    for game in games:
        report = reports.get(game.id)
        if report is None:
            continue
        out.append(
            {
                "game": game_summary(game),
                "status": report.status,
                "ply": report.ply,
                "line": report.line,
                "played": report.played,
                "expected": report.expected,
                "entry_id": report.entry_id,
                "followed": report.followed,
            }
        )
    return out


def flag_deviations(game_ids: list[int]) -> int:
    """Send back to training the repertoire moves I got wrong in these games.

    Returns the number of entries flagged.
    """
    if not game_ids:
        return 0
    flagged: set[int] = set()
    now = timezone.now()
    for color in COLORS:
        for start in range(0, len(game_ids), 500):
            chunk = game_ids[start : start + 500]
            for report in check_games(color, Q(game_id__in=chunk)):
                if report.status != "deviation" or report.entry_id in flagged:
                    continue
                entry = RepertoireEntry.objects.filter(pk=report.entry_id).first()
                if entry is None:
                    continue
                entry.srs_level = 0
                entry.due_at = now
                entry.lapses += 1
                entry.save(update_fields=["srs_level", "due_at", "lapses"])
                flagged.add(entry.id)
    return len(flagged)
