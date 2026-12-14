"""A crash that escapes the route handlers still answers the way the API answers.

Every 5xx the API's own handlers produce is an application/problem+json document
carrying a request_id (api/exceptions.py). The crash path in
security_headers_middleware, which catches whatever escapes the middleware chain,
was the one exception: it returned a bare {"detail": "Internal server error"}.

That body is not only a different shape, it is read differently. A client that
treats "5xx with no request_id" as "no answer came back" - the frontend does
exactly that in lib/apiProblem.ts isUnansweredProblem - reports a crashed server
as one that may still be starting up. The sentence claims something the server
knows to be false.

The middleware is exercised directly with a call_next that raises, because that is
the only way to reach this branch: anything raised inside the app is answered by
the app's own exception handlers before it gets here.
"""

from __future__ import annotations

import json
import uuid

import pytest
from starlette.requests import Request

from suspensionlab.backend.api.middleware import security_headers_middleware
from suspensionlab.backend.security.logging_config import request_id_ctx


def _request(path: str = "/api/v1/auth/register") -> Request:
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"api.suspensionlab.com")],
        "server": ("api.suspensionlab.com", 443),
        "client": ("127.0.0.1", 12345),
    }
    return Request(scope)


async def _boom(_request):
    raise RuntimeError("a middleware blew up")


@pytest.mark.asyncio
async def test_a_crash_escaping_the_app_answers_with_a_problem_document():
    crash_id = str(uuid.uuid4())
    token = request_id_ctx.set(crash_id)
    try:
        response = await security_headers_middleware(_request(), _boom)
    finally:
        request_id_ctx.reset(token)

    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    body = json.loads(response.body)
    assert body["request_id"] == crash_id, (
        "a 5xx with no request_id is read by clients as 'no answer came back', "
        "which tells the person the server may be starting up when it crashed"
    )
    assert body["type"].endswith("/internal_error")
    assert body["status"] == 500
    assert body["detail"] == "Internal server error"
    assert body["instance"] == "/api/v1/auth/register"


@pytest.mark.asyncio
async def test_the_crash_response_keeps_the_security_headers():
    token = request_id_ctx.set(str(uuid.uuid4()))
    try:
        response = await security_headers_middleware(_request(), _boom)
    finally:
        request_id_ctx.reset(token)

    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"
