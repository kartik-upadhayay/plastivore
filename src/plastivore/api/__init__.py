"""The HTTP layer. `http.server.ThreadingHTTPServer`, stdlib only.

FastAPI was VERIFIED to work on Python 3.14, so this is a choice, not a
limitation (D-009). Two reasons:

  * zero install means nothing to fail at the venue, and
  * a blocking 7-second GPU scan inside `async def` freezes the very SSE
    stream it is trying to emit. Getting threadpool offload and progress
    queueing exactly right is precisely the subtle bug a non-coding director
    cannot debug. With threads, long work in a handler is simply fine.
"""

from plastivore.api.jobs import Job, JobRegistry, JobState
from plastivore.api.validate import SequenceValidation, validate_sequence

__all__ = [
    "Job",
    "JobRegistry",
    "JobState",
    "SequenceValidation",
    "validate_sequence",
]
