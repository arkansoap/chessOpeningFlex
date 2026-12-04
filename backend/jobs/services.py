"""
Minimal background jobs: one thread per kind, progress kept in the database.

The app has a single user, so there is no queue and no broker: the job runs in a thread
of the web process that received the request. The job itself only writes to an in-memory
`JobState`; a second thread copies that state to the `Job` row every second and reads
back the stop request, which is how the other processes follow and stop the job.

A job that is asked to stop finishes its current step and exits.
"""

import logging
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.db import connection, transaction
from django.utils import timezone

from .models import Job

logger = logging.getLogger(__name__)

REPORT_EVERY = 1.0  # seconds between two copies of the state to the database
STALE_AFTER = timedelta(seconds=30)  # a running job silent for that long is dead
INTERRUPTED = "Interrompu : le serveur a redémarré. Relance pour reprendre où ça en était."


@dataclass
class JobState:
    """Progress of one run, as the job function sees and writes it."""

    kind: str
    status: str = Job.IDLE
    message: str = ""
    done: int = 0
    total: int = 0
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    result: dict = field(default_factory=dict)
    _stop: threading.Event = field(default_factory=threading.Event, repr=False)

    @property
    def stop_requested(self) -> bool:
        return self._stop.is_set()


# Jobs running in this process, to pass a stop request on without waiting for the reporter.
_local: dict[str, JobState] = {}
_local_lock = threading.Lock()


def _as_dict(job: Job) -> dict:
    return {
        "kind": job.kind,
        "status": job.status,
        "message": job.message,
        "done": job.done,
        "total": job.total,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "error": job.error or None,
        "result": job.result,
    }


def _is_dead(job: Job, now: datetime) -> bool:
    return job.status == Job.RUNNING and (
        job.heartbeat_at is None or now - job.heartbeat_at > STALE_AFTER
    )


def get(kind: str) -> dict:
    """State of the last run of this kind (an idle state when there never was one)."""
    job = Job.objects.filter(kind=kind).first()
    if job is None:
        return _as_dict(Job(kind=kind))
    if _is_dead(job, timezone.now()):
        Job.objects.filter(kind=kind, token=job.token, status=Job.RUNNING).update(
            status=Job.ERROR, error=INTERRUPTED, finished_at=job.heartbeat_at
        )
        job.refresh_from_db()
    return _as_dict(job)


def start(kind: str, target: Callable[[JobState], None]) -> tuple[dict, bool]:
    """Run `target(state)` in a thread unless a job of this kind is running.

    Returns the state and whether a new job was started.
    """
    now = timezone.now()
    token = uuid.uuid4().hex
    with transaction.atomic():
        # The row lock makes "is one running? then start" atomic across processes.
        Job.objects.get_or_create(kind=kind)
        job = Job.objects.select_for_update().get(kind=kind)
        if job.status == Job.RUNNING and not _is_dead(job, now):
            return _as_dict(job), False
        job.status, job.token = Job.RUNNING, token
        job.message, job.error, job.result = "", "", {}
        job.done = job.total = 0
        job.started_at, job.finished_at, job.heartbeat_at = now, None, now
        job.stop_requested = False
        job.save()

    state = JobState(kind=kind, status=Job.RUNNING, started_at=now)
    with _local_lock:
        _local[kind] = state
    threading.Thread(
        target=_run, args=(state, token, target), name=f"job-{kind}", daemon=True
    ).start()
    return _as_dict(job), True


def request_stop(kind: str) -> dict:
    Job.objects.filter(kind=kind, status=Job.RUNNING).update(stop_requested=True)
    with _local_lock:
        state = _local.get(kind)
    if state is not None and state.status == Job.RUNNING:
        state._stop.set()
    return get(kind)


def _run(state: JobState, token: str, target: Callable[[JobState], None]) -> None:
    finished = threading.Event()
    reporter = threading.Thread(
        target=_report, args=(state, token, finished), name=f"job-{state.kind}-report", daemon=True
    )
    reporter.start()
    try:
        target(state)
        if state.status == Job.RUNNING:
            state.status = Job.STOPPED if state.stop_requested else Job.DONE
    except Exception as exc:  # noqa: BLE001 - reported to the interface
        logger.exception("Job %s failed", state.kind)
        state.status = Job.ERROR
        state.error = str(exc)
    finally:
        state.finished_at = timezone.now()
        finished.set()
        reporter.join(timeout=10)
        try:
            _flush(state, token, final=True)
        except Exception:  # noqa: BLE001 - the stale heartbeat will tell the story
            logger.exception("Job %s: final state not saved", state.kind)
        # Each thread has its own database connection, and nothing else closes it.
        connection.close()


def _report(state: JobState, token: str, finished: threading.Event) -> None:
    try:
        while not finished.wait(REPORT_EVERY):
            try:
                _flush(state, token)
            except Exception:  # noqa: BLE001 - a database hiccup must not stop the job
                logger.exception("Job %s: progress not saved", state.kind)
                connection.close()
    finally:
        connection.close()


def _flush(state: JobState, token: str, final: bool = False) -> None:
    """Copy the in-memory state to the row of this run, and pick up a stop request."""
    values = {
        "message": state.message[:200],
        "done": state.done,
        "total": state.total,
        "result": dict(state.result),
        "heartbeat_at": timezone.now(),
    }
    if final:
        values.update(status=state.status, error=state.error or "", finished_at=state.finished_at)
    run = Job.objects.filter(kind=state.kind, token=token)
    if run.update(**values) == 0 or run.filter(stop_requested=True).exists():
        # Zero row: another run took over the row after this one was declared dead.
        state._stop.set()
