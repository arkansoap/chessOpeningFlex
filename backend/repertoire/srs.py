"""Spaced repetition over the repertoire, one position at a time.

Each entry ("in this position I play that move") has its own level. A correct answer
moves it one level up and pushes the next review further away; a wrong one sends it back
to the start. Intervals follow the usual ladder of opening trainers: 4 h, 1 d, 3 d, 1 w,
2 w, 1 month, 3 months, 6 months.
"""

from datetime import UTC, datetime, timedelta

import chess
from django.db import transaction
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from games import openings
from games.models import COLORS

from .models import RepertoireEntry, ReviewLog
from .services import entry_dict, is_due

INTERVALS = [
    timedelta(0),  # level 0: to learn
    timedelta(hours=4),
    timedelta(days=1),
    timedelta(days=3),
    timedelta(days=7),
    timedelta(days=14),
    timedelta(days=30),
    timedelta(days=90),
    timedelta(days=180),
]
MAX_LEVEL = len(INTERVALS) - 1
LEARNED_LEVEL = 4  # a week or more between two reviews
LONG_AGO = datetime.min.replace(tzinfo=UTC)


def _entries(color: str | None) -> list[RepertoireEntry]:
    entries = RepertoireEntry.objects.select_related("repertoire")
    if color in COLORS:
        entries = entries.filter(repertoire__color=color)
    return list(entries)


def queue(color: str | None, mode: str = "due") -> list[RepertoireEntry]:
    """Entries to ask, in order.

    "due": reviews that are due first (oldest first), then new moves starting with the
    shallowest, so that a line is learned from its root.
    "all": everything, least recently seen first.
    """
    now = timezone.now()
    items = _entries(color)
    if mode == "all":
        return sorted(items, key=lambda e: (e.last_reviewed_at or LONG_AGO, len(e.line_san), e.id))
    return sorted(
        (e for e in items if is_due(e, now)),
        key=lambda e: (
            e.reviews == 0 and e.lapses == 0,  # reviews and misses before new moves
            e.due_at or LONG_AGO,
            len(e.line_san.split()),
            e.id,
        ),
    )


def next_question(color: str | None, mode: str = "due", exclude: int | None = None) -> dict:
    items = queue(color, mode)
    remaining = len(items)
    candidates = [e for e in items if e.id != exclude] or items
    if not candidates:
        return {"question": None, "remaining": 0}
    entry = candidates[0]
    line = entry.line_san.split() if entry.line_san else []
    # The name of the position BEFORE my move: the hint must not give the answer away,
    # as "Ruy Lopez" would after 3.Bb5.
    opening = openings.classify_line(line)
    return {
        "remaining": remaining,
        "question": {
            "entry_id": entry.id,
            "color": entry.repertoire.color,
            "fen": entry.fen,
            "line": line,
            "opening": {"name": opening.name, "eco": opening.eco} if opening else None,
            "srs_level": entry.srs_level,
            "is_new": entry.reviews == 0,
        },
    }


@transaction.atomic
def answer(entry_id: int, move: str, reveal: bool = False) -> dict | None:
    """Check an answer and reschedule the entry.

    `reveal` records a failure without a move ("show me the answer").
    """
    entry = (
        RepertoireEntry.objects.select_for_update(of=("self",))
        .select_related("repertoire")
        .filter(pk=entry_id)
        .first()
    )
    if entry is None:
        return None
    correct = False
    if not reveal:
        board = chess.Board(entry.fen)
        try:
            played = board.parse_san(move)
        except ValueError:
            try:
                played = chess.Move.from_uci(move)
            except ValueError:
                played = None
        correct = played is not None and played.uci() == entry.move_uci

    now = timezone.now()
    if correct:
        entry.srs_level = min(entry.srs_level + 1, MAX_LEVEL)
        entry.due_at = now + INTERVALS[entry.srs_level]
    else:
        entry.srs_level = 0
        entry.due_at = now
        entry.lapses += 1
    entry.reviews += 1
    entry.last_reviewed_at = now
    entry.save()
    ReviewLog.objects.create(
        entry_id=entry.id, color=entry.repertoire.color, correct=correct, reviewed_at=now
    )
    return {"correct": correct, "entry": entry_dict(entry, with_opening=True)}


def stats(days: int = 30) -> dict:
    """Training activity over the last days and state of each repertoire."""
    since = timezone.now() - timedelta(days=days)
    rows = (
        ReviewLog.objects.filter(reviewed_at__gte=since)
        .annotate(day=TruncDate("reviewed_at"))
        .order_by()
        .values("day")
        .annotate(reviews=Count("pk"), right=Count("pk", filter=Q(correct=True)))
        .order_by("day")
    )
    now = timezone.now()
    per_color = {}
    for color in COLORS:
        entries = _entries(color)
        per_color[color] = {
            "entries": len(entries),
            "new": sum(1 for e in entries if e.reviews == 0),
            "due": sum(1 for e in entries if e.reviews > 0 and is_due(e, now)),
            "learned": sum(1 for e in entries if e.srs_level >= LEARNED_LEVEL),
        }
    return {
        "days": [
            {"date": row["day"].isoformat(), "reviews": row["reviews"], "correct": row["right"]}
            for row in rows
        ],
        "colors": per_color,
    }
