"""Engine evaluations, kept so that each position is analysed only once."""

from django.db import models


class PositionEval(models.Model):
    """Cached engine evaluation of a position, from the side to move."""

    key = models.CharField(max_length=100, primary_key=True)
    depth = models.IntegerField()
    cp = models.IntegerField(null=True, blank=True)
    mate = models.IntegerField(null=True, blank=True)
    best_uci = models.CharField(max_length=5, blank=True, default="")
    best_san = models.CharField(max_length=12, blank=True, default="")
    pv_san = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "évaluation de position"
        verbose_name_plural = "évaluations de positions"

    def __str__(self) -> str:
        return f"{self.key} (profondeur {self.depth})"
