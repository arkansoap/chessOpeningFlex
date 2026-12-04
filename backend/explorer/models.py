"""Answers of the Lichess opening explorer, kept a month."""

from django.db import models


class ExplorerCache(models.Model):
    """Cached response of the Lichess opening explorer."""

    cache_key = models.CharField(max_length=40, primary_key=True)
    payload = models.JSONField()
    fetched_at = models.DateTimeField()

    class Meta:
        verbose_name = "réponse de l'explorateur Lichess"
        verbose_name_plural = "réponses de l'explorateur Lichess"

    def __str__(self) -> str:
        return f"{self.cache_key} ({self.fetched_at:%d/%m/%Y})"
