"""Background jobs and their event streams.

A `JobRegistry` keeps a RING BUFFER of recent events per job, so a reconnect
can replay from `Last-Event-ID`. A projector cable knocked loose mid-scan
should reconnect and catch up, not lose the run. That is a real failure mode
on a stage, not a theoretical one.

Jobs run on ordinary threads. The GPU semaphore lives here too, because there
is exactly one GPU and two concurrent ESM-2 scans would exhaust 8 GiB: a judge
clicking twice must QUEUE, and be told it is queued, rather than crash.
"""

from __future__ import annotations

import threading
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable


class JobState(str, Enum):
    QUEUED = "queued"
    WAITING_FOR_GPU = "waiting_for_gpu"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class JobEvent:
    id: int
    event: str
    data: dict[str, Any]
    at: str


@dataclass
class Job:
    id: str
    kind: str
    state: JobState = JobState.QUEUED
    progress: float = 0.0
    stage: str = ""
    result: Any = None
    error: str | None = None
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    events: list[JobEvent] = field(default_factory=list)
    _next_event_id: int = 1
    _cancel: threading.Event = field(default_factory=threading.Event)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _new_event: threading.Condition | None = None
    ring_size: int = 512

    def __post_init__(self) -> None:
        self._new_event = threading.Condition(self._lock)

    # -- producer side -----------------------------------------------------

    def emit(self, event: str, **data: Any) -> JobEvent:
        with self._new_event:  # type: ignore[union-attr]
            ev = JobEvent(
                id=self._next_event_id,
                event=event,
                data=data,
                at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )
            self._next_event_id += 1
            self.events.append(ev)
            # Ring buffer: keep the tail. Replay is best-effort by design --
            # a client gone for longer than this gets the current state
            # instead, which is better than blocking forever on history.
            if len(self.events) > self.ring_size:
                del self.events[: len(self.events) - self.ring_size]
            self._new_event.notify_all()  # type: ignore[union-attr]
            return ev

    def set_state(self, state: JobState, **data: Any) -> None:
        self.state = state
        self.emit("state", state=state.value, **data)

    def set_progress(self, done: int, total: int, stage: str = "") -> None:
        self.progress = (done / total) if total else 0.0
        self.stage = stage
        self.emit("progress", done=done, total=total, stage=stage,
                  fraction=round(self.progress, 4))

    # -- cancellation ------------------------------------------------------

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    # -- consumer side -----------------------------------------------------

    def events_since(self, last_id: int) -> list[JobEvent]:
        with self._lock:
            return [e for e in self.events if e.id > last_id]

    def wait_for_event(self, last_id: int, timeout: float) -> list[JobEvent]:
        """Block until there is something after `last_id`, or time out.

        Returning an empty list is normal and means "send a keep-alive".
        """
        with self._new_event:  # type: ignore[union-attr]
            pending = [e for e in self.events if e.id > last_id]
            if pending:
                return pending
            self._new_event.wait(timeout)  # type: ignore[union-attr]
            return [e for e in self.events if e.id > last_id]

    @property
    def finished(self) -> bool:
        return self.state in (JobState.DONE, JobState.FAILED, JobState.CANCELLED)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "state": self.state.value,
            "progress": round(self.progress, 4),
            "stage": self.stage,
            "error": self.error,
            "created_at": self.created_at,
            "finished": self.finished,
        }


class JobRegistry:
    """All jobs in this process, and the single GPU semaphore."""

    def __init__(self, *, gpu_concurrency: int = 1, keep: int = 64) -> None:
        self._jobs: dict[str, Job] = {}
        self._order: list[str] = []
        self._lock = threading.Lock()
        self._keep = keep
        #: ONE global semaphore for ALL GPU access. Not an optimisation:
        #: 8 GiB of VRAM will not hold two concurrent ESM-2 scans.
        self.gpu = threading.Semaphore(gpu_concurrency)

    def create(self, kind: str) -> Job:
        job = Job(id=uuid.uuid4().hex[:16], kind=kind)
        with self._lock:
            self._jobs[job.id] = job
            self._order.append(job.id)
            while len(self._order) > self._keep:
                stale = self._order.pop(0)
                self._jobs.pop(stale, None)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def recent(self, n: int = 20) -> list[Job]:
        with self._lock:
            return [self._jobs[i] for i in self._order[-n:] if i in self._jobs]

    def run_in_background(
        self, job: Job, fn: Callable[[Job], Any], *, needs_gpu: bool = False
    ) -> None:
        """Start `fn(job)` on a thread, taking the GPU semaphore if needed."""

        def runner() -> None:
            try:
                if needs_gpu:
                    if not self.gpu.acquire(blocking=False):
                        # Tell the user they are queued rather than appearing
                        # frozen. This is the judge-clicks-twice case.
                        job.set_state(
                            JobState.WAITING_FOR_GPU,
                            message=(
                                "waiting for the GPU: another scan is running. "
                                "All GPU access is serialised because 8 GiB "
                                "will not hold two scans at once."
                            ),
                        )
                        self.gpu.acquire()
                try:
                    if job.cancelled:
                        job.set_state(JobState.CANCELLED)
                        return
                    job.set_state(JobState.RUNNING)
                    job.result = fn(job)
                    job.set_state(JobState.DONE)
                finally:
                    if needs_gpu:
                        self.gpu.release()
            except KeyboardInterrupt:
                job.set_state(JobState.CANCELLED)
            except Exception as exc:  # noqa: BLE001 - reported, never swallowed
                job.error = f"{type(exc).__name__}: {exc}"
                job.set_state(JobState.FAILED, error=job.error)
                job.emit("traceback", text=traceback.format_exc()[-4000:])

        threading.Thread(target=runner, name=f"job-{job.id}", daemon=True).start()
