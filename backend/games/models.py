"""
My games, indexed position by position.

The app is built around positions rather than games or lines: every imported game is
indexed ply by ply (`GamePly`), each ply carrying the key of the position it was played
from, so that all games merge into one tree and transpositions meet.

Text columns hold "" when there is nothing to say (Django's convention); the API turns
that into `null`.
"""

from django.db import models

WHITE = "white"
BLACK = "black"
COLORS = (WHITE, BLACK)


class SiteAccount(models.Model):
    """One of my accounts on a playing site; games are synced from it."""

    platform = models.CharField(max_length=20, primary_key=True)  # "chesscom" | "lichess"
    username = models.CharField(max_length=100)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    # Where the next sync resumes: last archive month for chess.com ("YYYY/MM"),
    # creation time in ms of the newest game for Lichess.
    sync_cursor = models.CharField(max_length=40, blank=True, default="")

    class Meta:
        verbose_name = "compte de jeu"
        verbose_name_plural = "comptes de jeu"

    def __str__(self) -> str:
        return f"{self.platform} : {self.username}"


class Game(models.Model):
    """A game of mine, imported from chess.com, Lichess or a PGN file."""

    platform = models.CharField(max_length=20)  # "chesscom" | "lichess" | "pgn"
    external_id = models.CharField(max_length=200)
    url = models.CharField(max_length=300, blank=True, default="")
    white = models.CharField(max_length=200)
    black = models.CharField(max_length=200)
    white_elo = models.IntegerField(null=True, blank=True)
    black_elo = models.IntegerField(null=True, blank=True)
    result = models.CharField(max_length=10)  # "1-0" | "0-1" | "1/2-1/2" | "*"
    # Which side I played and how it went, "" when I am not in the game.
    my_color = models.CharField(max_length=5, blank=True, default="")
    my_result = models.CharField(max_length=5, blank=True, default="")  # win | draw | loss
    opponent = models.CharField(max_length=200, blank=True, default="")
    opponent_elo = models.IntegerField(null=True, blank=True)
    # bullet | blitz | rapid | classical | daily
    time_class = models.CharField(max_length=12, blank=True, default="")
    rated = models.BooleanField(null=True, blank=True)
    played_at = models.DateTimeField(null=True, blank=True)
    eco = models.CharField(max_length=5, blank=True, default="")
    opening_name = models.CharField(max_length=200, blank=True, default="")
    moves_san = models.TextField(blank=True, default="")
    ply_count = models.IntegerField(default=0)
    imported_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "partie"
        constraints = [
            models.UniqueConstraint(
                fields=["platform", "external_id"], name="uq_games_platform_external_id"
            )
        ]
        indexes = [models.Index(fields=["my_color", "played_at"], name="ix_games_color_played_at")]

    def __str__(self) -> str:
        return f"{self.white} – {self.black} ({self.result})"


class GamePly(models.Model):
    """One of the first plies of a game, keyed by the position it starts from."""

    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="plies")
    ply = models.PositiveSmallIntegerField()  # 0 = White's first move
    key_before = models.CharField(max_length=100, db_index=True)
    key_after = models.CharField(max_length=100, db_index=True)
    san = models.CharField(max_length=12)
    uci = models.CharField(max_length=5)

    class Meta:
        verbose_name = "demi-coup"
        verbose_name_plural = "demi-coups"
        constraints = [
            models.UniqueConstraint(fields=["game", "ply"], name="uq_game_plies_game_ply")
        ]

    def __str__(self) -> str:
        return f"{self.game_id} #{self.ply} {self.san}"
