"""Importing games: parsing, my side, de-duplication, indexing."""

import pytest
from django.db.models import Count

from games.chess_utils import START_KEY
from games.ingest import import_pgn_text, time_class_from_control
from games.models import Game, GamePly, SiteAccount
from games.testing import SAMPLE_PGN, pgn


def counts(result: dict) -> dict:
    return {k: v for k, v in result.items() if k != "ids"}


def test_import_sets_my_side_and_result(sample_games):
    games = {g.opponent: g for g in Game.objects.all()}
    assert len(games) == 4
    assert (games["ann"].my_color, games["ann"].my_result) == ("white", "win")
    assert (games["bob"].my_color, games["bob"].my_result) == ("white", "loss")
    assert games["cat"].my_result == "draw"
    assert (games["dan"].my_color, games["dan"].my_result) == ("black", "win")
    assert games["bob"].opponent_elo == 1700
    assert games["bob"].time_class == "blitz"
    assert games["ann"].time_class == "rapid"
    assert games["ann"].played_at.isoformat() == "2026-10-01T00:00:00+00:00"


def test_importing_twice_does_not_duplicate(sample_games):
    result = import_pgn_text(SAMPLE_PGN)
    assert result == {"found": 4, "imported": 0, "unknown_side": 0, "ids": []}
    assert Game.objects.count() == 4


def test_import_returns_the_new_games(db):
    result = import_pgn_text(SAMPLE_PGN)
    assert sorted(result["ids"]) == sorted(Game.objects.values_list("id", flat=True))


def test_plies_are_keyed_by_position(sample_games):
    first = GamePly.objects.filter(ply=0)
    assert {p.key_before for p in first} == {START_KEY}
    # Games A (e4 e5 Nf3 Nc6) and C (Nf3 Nc6 e4 e5) transpose: same key at ply 4.
    keys = list(
        GamePly.objects.filter(ply=4, san="Bb5").values("key_before").annotate(n=Count("pk"))
    )
    assert len(keys) == 1 and keys[0]["n"] == 2


def test_opening_is_named_from_the_position(sample_games):
    games = {g.opponent: g for g in Game.objects.all()}
    assert games["ann"].opening_name.startswith("Ruy Lopez")
    assert games["bob"].opening_name.startswith("Italian Game")
    # Reached by transposition, still a Ruy Lopez.
    assert games["cat"].opening_name.startswith("Ruy Lopez")
    assert games["dan"].opening_name.startswith("Sicilian Defense")


@pytest.mark.django_db
def test_unknown_player_is_imported_without_side():
    result = import_pgn_text(pgn("x", "y", "1-0", "1. d4 d5"))
    assert counts(result) == {"found": 1, "imported": 1, "unknown_side": 1}
    game = Game.objects.get()
    assert (game.my_color, game.my_result, game.opponent) == ("", "", "")


@pytest.mark.django_db
def test_player_name_identifies_me_in_a_file():
    import_pgn_text(pgn("Dupont, Jean", "y", "1-0", "1. d4 d5"), player="dupont, jean")
    assert Game.objects.get().my_color == "white"


@pytest.mark.django_db
def test_pgn_from_either_site_matches_any_of_my_usernames():
    SiteAccount.objects.create(platform="chesscom", username="A")
    SiteAccount.objects.create(platform="lichess", username="B")
    import_pgn_text(pgn("x", "b", "0-1", "1. d4 d5"))
    assert Game.objects.get().my_color == "black"


@pytest.mark.django_db
def test_only_the_opening_is_indexed(settings):
    settings.MAX_INDEXED_PLIES = 3
    import_pgn_text(pgn("x", "y", "1-0", "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6"))
    game = Game.objects.get()
    assert game.ply_count == 6 and game.plies.count() == 3
    assert game.moves_san == "e4 e5 Nf3 Nc6 Bb5 a6"


@pytest.mark.django_db
def test_a_very_long_name_does_not_break_the_import():
    import_pgn_text(pgn("x" * 500, "y", "1-0", "1. d4 d5"))
    assert len(Game.objects.get().white) == 200


def test_time_class_from_control():
    assert time_class_from_control("60") == "bullet"
    assert time_class_from_control("180+2") == "blitz"
    assert time_class_from_control("600") == "rapid"
    assert time_class_from_control("1800+30") == "classical"
    assert time_class_from_control("1/86400") == "daily"
    assert time_class_from_control("-") is None
