"""Spaced repetition."""

from datetime import timedelta

import pytest
from django.utils import timezone

from config.api import api
from config.testing import LoggedInClient
from games.chess_utils import board_from
from repertoire import services, srs
from repertoire.models import RepertoireEntry, ReviewLog

client = LoggedInClient(api)
pytestmark = pytest.mark.django_db


def add(color, line, move):
    board, sans = board_from(line)
    entry, _ = services.upsert_entry(color, board, sans, move)
    return entry


def test_new_moves_come_root_first():
    deep = add("white", "e4 e5", "Nf3")
    root = add("white", "", "e4")
    first = srs.next_question("white")
    assert first["remaining"] == 2 and first["question"]["entry_id"] == root.id
    assert first["question"]["is_new"] and first["question"]["color"] == "white"
    second = srs.next_question("white", exclude=root.id)
    assert second["question"]["entry_id"] == deep.id and second["question"]["line"] == ["e4", "e5"]
    # The only move left is asked again rather than nothing.
    root.delete()
    assert srs.next_question("white", exclude=deep.id)["question"]["entry_id"] == deep.id


def test_correct_answers_climb_the_ladder():
    entry = add("white", "", "e4")
    result = srs.answer(entry.id, "e4")
    assert result["correct"] and result["entry"]["srs_level"] == 1
    entry.refresh_from_db()
    assert timedelta(hours=3) < entry.due_at - timezone.now() <= timedelta(hours=4)
    assert srs.next_question("white")["question"] is None
    result = srs.answer(entry.id, "e2e4")  # UCI accepted too
    assert result["entry"]["srs_level"] == 2
    RepertoireEntry.objects.filter(pk=entry.pk).update(srs_level=srs.MAX_LEVEL)
    assert srs.answer(entry.id, "e4")["entry"]["srs_level"] == srs.MAX_LEVEL


def test_a_mistake_resets_the_move():
    entry = add("white", "", "e4")
    RepertoireEntry.objects.filter(pk=entry.pk).update(srs_level=5)
    result = srs.answer(entry.id, "d4")
    assert not result["correct"] and result["entry"]["srs_level"] == 0
    entry.refresh_from_db()
    assert entry.lapses == 1 and srs.next_question("white")["remaining"] == 1
    assert not srs.answer(entry.id, "", reveal=True)["correct"]
    assert not srs.answer(entry.id, "n'importe quoi")["correct"]
    assert srs.answer(999999, "e4") is None
    assert list(ReviewLog.objects.values_list("correct", flat=True)) == [False, False, False]


def test_missed_moves_come_before_new_ones():
    add("white", "", "e4")
    missed = add("white", "e4 e5", "Nf3")
    RepertoireEntry.objects.filter(pk=missed.pk).update(lapses=1, due_at=timezone.now())
    assert srs.next_question("white")["question"]["entry_id"] == missed.id


def test_colour_filter_and_all_mode():
    white = add("white", "", "e4")
    black = add("black", "e4", "c5")
    assert srs.next_question("black")["question"]["entry_id"] == black.id
    assert srs.next_question(None)["remaining"] == 2
    srs.answer(white.id, "e4")
    srs.answer(black.id, "c5")
    assert srs.next_question(None)["question"] is None
    everything = srs.next_question(None, mode="all")
    assert everything["remaining"] == 2 and everything["question"]["entry_id"] == white.id


def test_stats_and_api():
    entry = add("white", "", "e4")
    question = client.get("/training/next", params={"color": "white"}).json()
    assert question["question"]["entry_id"] == entry.id
    answer = client.post("/training/answer", json={"entry_id": entry.id, "move": "e4"})
    assert answer.json()["correct"] is True
    stats = client.get("/training/stats").json()
    assert stats["days"] == [{"date": timezone.localdate().isoformat(), "reviews": 1, "correct": 1}]
    assert stats["colors"]["white"] == {"entries": 1, "new": 0, "due": 0, "learned": 0}
    missing = client.post("/training/answer", json={"entry_id": 999999, "move": "e4"})
    assert missing.status_code == 404
    assert client.get("/training/next", params={"color": "green"}).status_code == 400
    assert client.get("/training/next", params={"exclude": entry.id}).json()["question"] is None


def test_stats_group_answers_by_local_day_and_forget_old_ones():
    entry = add("white", "", "e4")
    now = timezone.now()
    for days, correct in ((0, True), (0, False), (3, True), (40, True)):
        ReviewLog.objects.create(
            entry_id=entry.id, color="white", correct=correct, reviewed_at=now - timedelta(days)
        )
    days = srs.stats(30)["days"]
    assert [(d["reviews"], d["correct"]) for d in days] == [(1, 1), (2, 1)]  # oldest first
    assert days[-1]["date"] == timezone.localdate().isoformat()
    RepertoireEntry.objects.filter(pk=entry.pk).update(srs_level=srs.LEARNED_LEVEL, reviews=4)
    assert srs.stats()["colors"]["white"]["learned"] == 1


def test_the_opening_hint_names_the_position_before_my_move():
    # After 3.Bb5 the position is the Ruy Lopez: the hint must stay on the knight move.
    add("white", "e4 e5 Nf3 Nc6", "Bb5")
    question = srs.next_question("white")["question"]
    assert question["opening"]["name"] and "Ruy Lopez" not in question["opening"]["name"]
    assert question["opening"]["eco"]
    RepertoireEntry.objects.all().delete()
    add("white", "", "e4")
    assert srs.next_question("white")["question"]["opening"] is None


def test_twins_are_asked_once_and_answered_together():
    main = services.get_repertoire("white")
    italian = services.create_repertoire("Italienne", "white")
    add("white", "", "e4")
    twin, _ = services.upsert_entry(italian, *board_from(""), "e4")
    assert srs.next_question("white")["remaining"] == 1
    assert srs.next_question(None, repertoire_id=italian.id)["question"]["entry_id"] == twin.id
    asked = srs.next_question("white")["question"]
    assert asked["repertoire"] in ("Blancs", "Italienne")
    assert srs.answer(asked["entry_id"], "e4")["correct"]
    levels = set(RepertoireEntry.objects.values_list("srs_level", flat=True))
    assert levels == {1}  # both moved
    assert main.entries.get().reviews == italian.entries.get().reviews == 1


def test_any_scope_accepts_the_move_of_another_repertoire():
    main = services.get_repertoire("white")
    london = services.create_repertoire("Londres", "white")
    e4 = add("white", "", "e4")
    d4, _ = services.upsert_entry(london, *board_from(""), "d4")
    result = srs.answer(e4.id, "d4")
    assert result["correct"] and result["credited_repertoire"] == "Londres"
    assert result["asked"]["move_san"] == "e4" and result["asked"]["repertoire"] == "Blancs"
    d4.refresh_from_db()
    e4.refresh_from_db()
    assert (d4.srs_level, e4.reviews) == (1, 0)  # e4 stays to be asked
    # Training one repertoire: only its own move.
    strict = srs.answer(e4.id, "d4", strict=True)
    assert not strict["correct"] and "credited_repertoire" not in strict
    assert main.entries.get().lapses == 1
