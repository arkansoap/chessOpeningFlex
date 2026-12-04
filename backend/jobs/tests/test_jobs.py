"""Background jobs: real threads and a real database, hence `transaction=True` (a thread
has its own connection and would not see the data of a test wrapped in a transaction)."""

import threading
import time

import pytest
from django.utils import timezone

from jobs import services
from jobs.models import Job

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def fast_reports(monkeypatch):
    monkeypatch.setattr(services, "REPORT_EVERY", 0.05)


def wait_until(condition, timeout: float = 5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.02)
    raise AssertionError("condition not met in time")


def finished(kind: str) -> bool:
    return services.get(kind)["status"] != Job.RUNNING


def test_a_job_that_never_ran_is_idle():
    state = services.get("sync")
    assert state["status"] == "idle" and state["result"] == {} and state["error"] is None
    assert not Job.objects.exists()
    assert services.request_stop("sync")["status"] == "idle"


def test_job_runs_and_reports_its_result():
    def work(state):
        state.total = 3
        state.done = 3
        state.message = "3 / 3"
        state.result["imported"] = 3

    state, started = services.start("sync", work)
    assert started and state["status"] == "running" and state["started_at"]
    wait_until(lambda: finished("sync"))
    final = services.get("sync")
    assert (final["status"], final["done"], final["total"]) == ("done", 3, 3)
    assert final["message"] == "3 / 3" and final["result"] == {"imported": 3}
    assert final["finished_at"] and final["error"] is None


def test_progress_is_visible_while_the_job_runs_and_it_can_be_stopped():
    release = threading.Event()

    def work(state):
        state.total, state.done, state.message = 10, 4, "4 / 10"
        while not state.stop_requested and not release.is_set():
            time.sleep(0.01)

    services.start("analysis", work)
    try:
        wait_until(lambda: services.get("analysis")["done"] == 4)
        assert services.get("analysis")["status"] == "running"
        # A second request while it runs starts nothing.
        again, started = services.start("analysis", lambda state: None)
        assert not started and again["status"] == "running"
        services.request_stop("analysis")
        wait_until(lambda: finished("analysis"))
        assert services.get("analysis")["status"] == "stopped"
    finally:
        release.set()


def test_stop_asked_from_another_process_reaches_the_job(monkeypatch):
    """Another gunicorn worker only has the database to pass the request on."""

    def work(state):
        while not state.stop_requested:
            time.sleep(0.01)

    services.start("sync", work)
    monkeypatch.setattr(services, "_local", {})  # this "process" does not run the job
    services.request_stop("sync")
    wait_until(lambda: finished("sync"))
    assert services.get("sync")["status"] == "stopped"


def test_failure_is_reported_and_a_new_run_starts_clean():
    def boom(state):
        state.result["chesscom"] = 2
        raise RuntimeError("chess.com : injoignable")

    services.start("sync", boom)
    wait_until(lambda: finished("sync"))
    failed = services.get("sync")
    assert failed["status"] == "error" and failed["error"] == "chess.com : injoignable"

    state, started = services.start("sync", lambda state: None)
    assert started and state["error"] is None and state["result"] == {}
    wait_until(lambda: finished("sync"))
    assert services.get("sync")["status"] == "done"


def test_a_job_whose_process_died_is_reported_and_can_be_restarted():
    """A deployment killed the worker: the row says "running" but nothing writes to it."""
    old = timezone.now() - services.STALE_AFTER * 2
    Job.objects.create(
        kind="analysis", status=Job.RUNNING, done=40, total=100, heartbeat_at=old, token="dead"
    )
    state = services.get("analysis")
    assert state["status"] == "error" and "redémarré" in state["error"]
    assert state["done"] == 40

    Job.objects.filter(kind="analysis").update(status=Job.RUNNING)  # still looks alive
    _, started = services.start("analysis", lambda state: None)
    assert started
    wait_until(lambda: finished("analysis"))
    assert services.get("analysis")["status"] == "done"


def test_a_run_that_was_replaced_stops_and_does_not_write_over_the_new_one():
    release = threading.Event()
    stopped = threading.Event()

    def old_run(state):
        while not state.stop_requested and not release.is_set():
            time.sleep(0.01)
        if state.stop_requested:
            stopped.set()

    services.start("sync", old_run)
    try:
        # Declared dead by mistake (the machine froze for a while), then replaced.
        Job.objects.filter(kind="sync").update(token="new", message="le nouveau")
        assert stopped.wait(5)
        time.sleep(0.2)
        job = Job.objects.get(kind="sync")
        assert (job.token, job.message, job.status) == ("new", "le nouveau", Job.RUNNING)
    finally:
        release.set()
