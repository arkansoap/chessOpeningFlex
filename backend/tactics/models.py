"""My games scanned move by move, and the tactics I missed in them."""

from django.db import models

from games.models import Game


class GameScan(models.Model):
    """The evaluation of every position of one of my games.

    `evals` holds one entry per position, from the starting one to the final one:
    `[cp, mate, best_uci, pv_uci]`, from the side to move. Kept so that the missed
    tactics can be found again with other thresholds without running the engine.
    """

    game = models.OneToOneField(
        Game, on_delete=models.CASCADE, primary_key=True, related_name="scan"
    )
    depth = models.IntegerField()
    evals = models.JSONField(default=list)
    scanned_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "partie analysée"
        verbose_name_plural = "parties analysées"

    def __str__(self) -> str:
        return f"Partie {self.game_id} ({len(self.evals)} positions)"


class MissedTactic(models.Model):
    """A moment of a game where a clearly winning move was on the board and I played
    another one. Evaluations are given from my side."""

    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="missed_tactics")
    # Index of my move in the game: `moves_san.split()[ply]`.
    ply = models.IntegerField()
    fen = models.CharField(max_length=100)
    played_san = models.CharField(max_length=12)
    played_uci = models.CharField(max_length=5)
    best_san = models.CharField(max_length=12)
    best_uci = models.CharField(max_length=5)
    pv_san = models.TextField(blank=True, default="")
    best_cp = models.IntegerField(null=True, blank=True)
    best_mate = models.IntegerField(null=True, blank=True)
    played_cp = models.IntegerField(null=True, blank=True)
    played_mate = models.IntegerField(null=True, blank=True)
    # What my move gave away: in expected points (0-100), the order of the list.
    cost = models.FloatField()

    class Meta:
        verbose_name = "tactique manquée"
        verbose_name_plural = "tactiques manquées"
        constraints = [models.UniqueConstraint(fields=["game", "ply"], name="uq_missed_game_ply")]
        indexes = [models.Index(fields=["-cost"], name="missed_cost_idx")]

    def __str__(self) -> str:
        return f"{self.played_san} au lieu de {self.best_san} (partie {self.game_id})"


class Puzzle(models.Model):
    """A missed tactic once checked deeper: an exercise when its solution is clear-cut,
    or the reason it is not one (kept so that it is not checked again).

    Keyed by the game and the move, not by the missed tactic itself: rebuilding the list
    of missed tactics leaves the exercises, and later their review history, alone.
    """

    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="puzzles")
    ply = models.IntegerField()
    # The position I was to play in, and the solution from there: my move, the
    # opponent's best reply, my move… ending on a move of mine.
    fen = models.CharField(max_length=100)
    moves_uci = models.TextField(blank=True, default="")
    themes = models.JSONField(default=list)
    valid = models.BooleanField(default=False)
    reason = models.CharField(max_length=100, blank=True, default="")
    depth = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    # Spaced repetition (tactics/training.py): level 0 is new or missed last time.
    srs_level = models.IntegerField(default=0)
    due_at = models.DateTimeField(null=True, blank=True)
    last_reviewed_at = models.DateTimeField(null=True, blank=True)
    reviews = models.IntegerField(default=0)
    lapses = models.IntegerField(default=0)

    class Meta:
        verbose_name = "exercice"
        verbose_name_plural = "exercices"
        constraints = [models.UniqueConstraint(fields=["game", "ply"], name="uq_puzzle_game_ply")]

    def __str__(self) -> str:
        return f"Exercice partie {self.game_id}, demi-coup {self.ply}"


class PuzzleAttempt(models.Model):
    """One go at an exercise, kept for the statistics by theme."""

    puzzle = models.ForeignKey(Puzzle, on_delete=models.CASCADE, related_name="attempts")
    attempted_at = models.DateTimeField(db_index=True)
    success = models.BooleanField()
    # Solved by a mate longer than the solution's.
    slower = models.BooleanField(default=False)

    class Meta:
        verbose_name = "tentative d'exercice"
        verbose_name_plural = "tentatives d'exercice"

    def __str__(self) -> str:
        return f"{self.attempted_at:%d/%m/%Y %H:%M} — {'réussi' if self.success else 'raté'}"
