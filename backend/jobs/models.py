"""
State of the background jobs (game sync, engine analysis), one row per kind.

It lives in the database rather than in memory: gunicorn runs several processes, and the
one that answers "how far is the sync?" is not always the one running it.
"""

from django.db import models


class Job(models.Model):
    IDLE, RUNNING, DONE, ERROR, STOPPED = "idle", "running", "done", "error", "stopped"

    kind = models.CharField(max_length=20, primary_key=True)
    status = models.CharField(max_length=10, default=IDLE)
    message = models.CharField(max_length=200, blank=True, default="")
    done = models.IntegerField(default=0)
    total = models.IntegerField(default=0)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    error = models.TextField(blank=True, default="")
    result = models.JSONField(default=dict, blank=True)
    stop_requested = models.BooleanField(default=False)
    # Written every second by the process running the job: a "running" row whose
    # heartbeat is old belongs to a process that died (restart, deployment).
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    # Identifies one run, so that a thread that outlived its run cannot write over the next.
    token = models.CharField(max_length=32, blank=True, default="")

    class Meta:
        verbose_name = "tâche de fond"
        verbose_name_plural = "tâches de fond"

    def __str__(self) -> str:
        return f"{self.kind} — {self.status}"
