"""Checking my games against my repertoires.

Each game is followed from the start with every repertoire of its colour. On my moves the
repertoires still followed are looked up: those playing my move go on, the others are
dropped. When none has a move there it is a *gap* (the repertoire stops, usually after an
opponent's move I have not prepared); when some have one but none is mine it is a
*deviation* (I forgot my line). The game belongs to the repertoires that followed it the
longest (`repertoire_ids`).
"""

from collections import Counter
from dataclasses import dataclass, field

from django.db.models import Q
from django.utils import timezone

from games import openings
from games.models import COLORS, Game, GamePly
from games.tree import NEWEST_FIRST, GameFilters, game_summary

from .models import RepertoireEntry
from .services import entries_by_key, repertoires, twins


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
    repertoire_ids: list[int] = field(default_factory=list)  # the repertoires it followed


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
    color: str,
    plies: list[tuple],
    books: dict[int, dict[str, RepertoireEntry]],
    game_id: int,
) -> GameReport:
    """`books`: repertoire id -> its entries by position, in the order of the repertoires."""
    my_parity = 0 if color == "white" else 1
    line: list[str] = []
    followed = 0
    alive = list(books)
    for ply, key, san, uci in plies:
        if ply % 2 == my_parity:
            having = [rid for rid in alive if key in books[rid]]
            if not having:
                return GameReport(
                    game_id,
                    "gap",
                    ply,
                    line,
                    key,
                    played=san,
                    followed=followed,
                    repertoire_ids=alive,
                )
            matching = [rid for rid in having if books[rid][key].move_uci == uci]
            if not matching:
                entry = books[having[0]][key]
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
                    repertoire_ids=having,
                )
            alive = matching
            followed += 1
        line = line + [san]
    return GameReport(game_id, "covered", len(plies), line, followed=followed, repertoire_ids=alive)


def books_of(color: str) -> dict[int, dict[str, RepertoireEntry]]:
    return {rep.id: entries_by_key(rep) for rep in repertoires(color)}


def check_games(color: str, which: Q | None = None) -> list[GameReport]:
    books = books_of(color)
    plies = _load_plies(color, which if which is not None else Q())
    return [check_game(color, game_plies, books, gid) for gid, game_plies in plies.items()]


def coverage(filters: GameFilters, repertoire_id: int | None = None) -> dict:
    """How far my repertoires carry me, and where they stop most often.

    With `repertoire_id`, only the games that followed that repertoire count.
    """
    reports = check_games(filters.color, filters.q("game__"))
    if repertoire_id is not None:
        reports = [r for r in reports if repertoire_id in r.repertoire_ids]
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
                    "repertoire_ids": set(),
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
                    "repertoire_ids": set(),
                },
            )
        else:
            continue
        bucket["repertoire_ids"].update(report.repertoire_ids)
        bucket["games"] += 1
        bucket["played"][report.played] += 1
        if when and (bucket["last_played"] is None or when > bucket["last_played"]):
            bucket["last_played"] = when

    order_ids = [rep.id for rep in repertoires(filters.color)]

    def finish(bucket: dict) -> dict:
        opening = openings.classify_line(bucket["line"])
        order = {rid: i for i, rid in enumerate(order_ids)}
        return {
            **bucket,
            "repertoire_ids": sorted(bucket["repertoire_ids"], key=lambda rid: order.get(rid, 0)),
            "opening": opening.name if opening else None,
            "played": [{"san": san, "games": n} for san, n in bucket["played"].most_common(4)],
            "last_played": bucket["last_played"].isoformat() if bucket["last_played"] else None,
        }

    return {
        "color": filters.color,
        "repertoire_id": repertoire_id,
        "games": total,
        "covered": by_status.get("covered", 0),
        "with_deviation": by_status.get("deviation", 0),
        "with_gap": by_status.get("gap", 0),
        # Average number of my own moves played "by the book" per game.
        "average_followed": round(sum(r.followed for r in reports) / total, 1) if total else 0.0,
        "gaps": sorted((finish(g) for g in gaps.values()), key=lambda g: -g["games"]),
        "deviations": sorted((finish(d) for d in deviations.values()), key=lambda d: -d["games"]),
    }


def review(color: str, limit: int = 30, repertoire_id: int | None = None) -> list[dict]:
    """My most recent games, each with the point where it left my repertoires.

    With `repertoire_id`, only the games that followed that repertoire."""
    games = list(Game.objects.filter(my_color=color).order_by(NEWEST_FIRST, "-id")[:limit])
    if not games:
        return []
    reports = {r.game_id: r for r in check_games(color, Q(game_id__in=[g.id for g in games]))}
    out = []
    for game in games:
        report = reports.get(game.id)
        if report is None or (
            repertoire_id is not None and repertoire_id not in report.repertoire_ids
        ):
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
                "repertoire_ids": report.repertoire_ids,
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
                # The same move in my other repertoires was missed as well.
                for twin in twins(entry):
                    twin.srs_level = 0
                    twin.due_at = now
                    twin.lapses += 1
                    twin.save(update_fields=["srs_level", "due_at", "lapses"])
                    flagged.add(twin.id)
    return len(flagged)
