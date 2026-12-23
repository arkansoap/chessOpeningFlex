"""Fixtures shared by the tests of every app."""

import pytest

from games.ingest import import_pgn_text
from games.models import SiteAccount
from games.testing import SAMPLE_PGN


@pytest.fixture
def sample_games(db):
    """Database holding my account and the four sample games."""
    SiteAccount.objects.create(platform="chesscom", username="Me")
    import_pgn_text(SAMPLE_PGN)


@pytest.fixture(autouse=True)
def no_background_tactics_scan(settings):
    """A sync in a test must not start a real engine in a background thread."""
    settings.TACTICS_AUTO_SCAN_MAX = 0
