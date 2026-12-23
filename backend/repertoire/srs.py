"""Spaced repetition over the repertoire, one position at a time.

Each entry ("in this position I play that move") has its own level; twins (the same move
in the same position in several repertoires of a colour) are one thing to remember: they
are asked once and an answer moves them together. A correct answer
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
from .services import SRS_FIELDS, entry_dict, is_due, twins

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


def _entries(color: str | None, repertoire_id: int | None = None) -> list[RepertoireEntry]:
    """Entries to train, one per twin group unless a single repertoire is asked."""
    entries = RepertoireEntry.objects.select_related("repertoire").order_by("id")
    if repertoire_id is not None:
        return list(entries.filter(repertoire_id=repertoire_id))
    if color in COLORS:
        entries = entries.filter(repertoire__color=color)
    seen: set[tuple[str, str, str]] = set()
    out = []
    for entry in entries:
        twin_key = (entry.repertoire.color, entry.position_key, entry.move_uci)
        if twin_key not in seen:
            seen.add(twin_key)
            out.append(entry)
    return out


def queue(
    color: str | None, mode: str = "due", repertoire_id: int | None = None
) -> list[RepertoireEntry]:
    """Entries to ask, in order.

    "due": reviews that are due first (oldest first), then new moves starting with the
    shallowest, so that a line is learned from its root.
    "all": everything, least recently seen first.
    """
    now = timezone.now()
    items = _entries(color, repertoire_id)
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


def next_question(
    color: str | None,
    mode: str = "due",
    exclude: int | None = None,
    repertoire_id: int | None = None,
) -> dict:
    items = queue(color, mode, repertoire_id)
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
            "repertoire": entry.repertoire.name,
            "fen": entry.fen,
            "line": line,
            "opening": {"name": opening.name, "eco": opening.eco} if opening else None,
            "srs_level": entry.srs_level,
            "is_new": entry.reviews == 0,
        },
    }


@transaction.atomic
def answer(entry_id: int, move: str, reveal: bool = False, strict: bool = False) -> dict | None:
    """Check an answer and reschedule the entry with its twins.

    `reveal` records a failure without a move ("show me the answer"). Unless `strict`
    (training one repertoire), my move in another repertoire of the colour for the same
    position is right too: that move is credited, and the one asked stays due.
    """
    entry = (
        RepertoireEntry.objects.select_for_update(of=("self",))
        .select_related("repertoire")
        .filter(pk=entry_id)
        .first()
    )
    if entry is None:
        return None
    played = None
    if not reveal:
        board = chess.Board(entry.fen)
        try:
            played = board.parse_san(move).uci()
        except ValueError:
            try:
                played = chess.Move.from_uci(move).uci()
            except ValueError:
                played = None

    credited = entry
    if played is not None and played != entry.move_uci and not strict:
        other = (
            RepertoireEntry.objects.select_related("repertoire")
            .filter(
                repertoire__color=entry.repertoire.color,
                position_key=entry.position_key,
                move_uci=played,
            )
            .order_by("repertoire__position", "id")
            .first()
        )
        if other is not None:
            credited = other
    correct = played is not None and played == credited.move_uci

    now = timezone.now()
    if correct:
        credited.srs_level = min(credited.srs_level + 1, MAX_LEVEL)
        credited.due_at = now + INTERVALS[credited.srs_level]
    else:
        credited.srs_level = 0
        credited.due_at = now
        credited.lapses += 1
    credited.reviews += 1
    credited.last_reviewed_at = now
    credited.save()
    for twin in twins(credited):
        if twin.pk != credited.pk:
            for name in SRS_FIELDS:
                setattr(twin, name, getattr(credited, name))
            twin.save(update_fields=list(SRS_FIELDS))
    ReviewLog.objects.create(
        entry_id=credited.id, color=credited.repertoire.color, correct=correct, reviewed_at=now
    )
    result = {"correct": correct, "entry": entry_dict(credited, with_opening=True)}
    if credited.pk != entry.pk:
        # Right, but the move of another repertoire: the one asked is shown too.
        result["credited_repertoire"] = credited.repertoire.name
        result["asked"] = {
            **entry_dict(entry, with_opening=True),
            "repertoire": entry.repertoire.name,
        }
    return result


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
