"""
My repertoires: each one a map "position -> the move I play there".

A colour may have several repertoires (themes). The opponent's replies are not stored: a
reply is covered when the position it leads to has an entry.
"""

from django.db import models
from django.utils import timezone


class Repertoire(models.Model):
    """One of my repertoires, for one colour."""

    name = models.CharField(max_length=100)
    color = models.CharField(max_length=5)  # "white" | "black"
    # Order within the colour; the first one is the default repertoire of the colour.
    position = models.IntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "répertoire"
        ordering = ["-color", "position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["color", "name"], name="uq_repertoire_color_name")
        ]

    def __str__(self) -> str:
        return self.name


class RepertoireEntry(models.Model):
    """The move I play in one position, with its spaced-repetition state."""

    repertoire = models.ForeignKey(Repertoire, on_delete=models.CASCADE, related_name="entries")
    position_key = models.CharField(max_length=100)
    fen = models.CharField(max_length=100)
    # One move order reaching the position, for display and opening naming.
    line_san = models.TextField(blank=True, default="")
    move_san = models.CharField(max_length=12)
    move_uci = models.CharField(max_length=5)
    comment = models.TextField(blank=True, default="")
    source = models.CharField(max_length=20, default="manual")
    created_at = models.DateTimeField(auto_now_add=True)
    # When the current move was chosen: a leak played again after it is a relapse.
    chosen_at = models.DateTimeField(default=timezone.now)

    # Spaced repetition. Level 0 = never learned (or just failed).
    srs_level = models.IntegerField(default=0)
    due_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_reviewed_at = models.DateTimeField(null=True, blank=True)
    reviews = models.IntegerField(default=0)
    lapses = models.IntegerField(default=0)

    class Meta:
        verbose_name = "coup du répertoire"
        verbose_name_plural = "coups du répertoire"
        constraints = [
            models.UniqueConstraint(
                fields=["repertoire", "position_key"], name="uq_entries_repertoire_position"
            )
        ]

    def __str__(self) -> str:
        return f"{self.line_san} → {self.move_san}".strip()


class ReviewLog(models.Model):
    """One answer given in training, kept for the progress statistics.

    `entry_id` is a plain number, not a foreign key: the log outlives the entry.
    """

    entry_id = models.BigIntegerField(db_index=True)
    color = models.CharField(max_length=5)
    reviewed_at = models.DateTimeField(db_index=True)
    correct = models.BooleanField()

    class Meta:
        verbose_name = "réponse à l'entraînement"
        verbose_name_plural = "réponses à l'entraînement"

    def __str__(self) -> str:
        return f"{self.reviewed_at:%d/%m/%Y %H:%M} — {'juste' if self.correct else 'faux'}"
