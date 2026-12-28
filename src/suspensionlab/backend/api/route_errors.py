"""One sentence for an unexpected failure, in one place.

A dozen routes wrapped a service call in a catch-all and answered HTTP 400
"The request could not be processed. Check the submitted parameters and try
again." for anything that came out of it. Some of what came out was the
service's own refusal, which belongs at 4xx with its own sentence. The rest
was a fault in this process, and telling the caller to check their parameters
put our crash on their side of the table.

The rule these helpers support:

  * an HTTPException raised deliberately is re-raised untouched, so every real
    refusal keeps its own status and its own sentence;
  * a refusal the service declares through its own exception family keeps a
    4xx, and its sentence replaces the generic one;
  * anything else leaves as a 5xx whose detail says the failure was ours, says
    nothing about the caller's parameters, names no cause it has not
    established, and leaves the request id in the problem+json envelope to
    trace it.
"""
from __future__ import annotations

from fastapi import HTTPException

# Deliberately says nothing about the request: at this point nothing about it
# has been established as the cause, and the caller cannot act on a guess.
INTERNAL_FAILURE_DETAIL = (
    "The request could not be completed: an unexpected failure occurred inside our service. "
    "This is not a rejection of your request, and it says nothing about the parameters you sent. "
    "The request id above identifies this failure in our logs."
)


def internal_failure(exc: BaseException) -> HTTPException:
    """The 500 a route raises for an exception it did not expect.

    Returned rather than raised so the caller can use ``raise ... from exc`` and
    keep the original traceback chained in the log.
    """
    return HTTPException(status_code=500, detail=INTERNAL_FAILURE_DETAIL)
