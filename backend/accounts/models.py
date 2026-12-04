"""
Signing in to the app. The account itself is a Django user (`auth.User`), created with
`createsuperuser`; only the memory of failed attempts lives here.

It is kept in the database rather than in memory: gunicorn runs several processes, a
counter per process would multiply the number of attempts allowed and would be wiped at
every restart.
"""

from django.db import models


class LoginFailure(models.Model):
    ip = models.CharField(max_length=45, help_text="Address the attempt came from (IPv4 or IPv6).")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "essai de connexion raté"
        verbose_name_plural = "essais de connexion ratés"

    def __str__(self) -> str:
        return f"{self.ip} — {self.created_at:%d/%m/%Y %H:%M}"
