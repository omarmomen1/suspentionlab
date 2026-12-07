from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from suspensionlab.backend.core.errors import AppError
from suspensionlab.backend.api.validation_messages import explain_all, summarize
from opentelemetry import trace
from suspensionlab.backend.security.logging_config import request_id_ctx

def register_exception_handlers(app):
    # SL-19: every HTTPException leaves as application/problem+json with a
    # request_id, so clients never have to parse two different error shapes.
    # A bare {"detail": ...} response is the one shape the frontend cannot
    # correlate with a log line.
    from fastapi import HTTPException as _HTTPException
    from fastapi.responses import JSONResponse as _JSONResponse

    @app.exception_handler(_HTTPException)
    async def http_exception_handler(request, exc: _HTTPException):
        request_id = request_id_ctx.get()
        detail = exc.detail
        if isinstance(detail, (dict, list)):
            problem_detail = detail
        else:
            problem_detail = str(detail)
        body = {
            "type": f"https://api.suspensionlab.com/errors/http_{exc.status_code}",
            "title": "Application Error",
            "status": exc.status_code,
            "detail": problem_detail,
            "instance": request.url.path,
            "request_id": request_id,
        }
        headers = dict(exc.headers or {})
        headers.setdefault("Content-Type", "application/problem+json")
        return _JSONResponse(status_code=exc.status_code, content=body, headers=headers)

    from suspensionlab.physics.corner_mass import MissingCornerMass, NonPhysicalCornerMass

    @app.exception_handler(NonPhysicalCornerMass)
    async def non_physical_corner_mass_handler(request, exc: NonPhysicalCornerMass):
        # A supplied mass that cannot be a mass. Refused, never replaced by an assumption,
        # and the message names the field and the value so the page can point at the box.
        return JSONResponse(
            status_code=400,
            media_type="application/problem+json",
            content={
                "type": "https://suspensionlab.app/errors/non-physical-corner-mass",
                "title": "A supplied corner mass is not physical",
                "status": 400,
                "detail": str(exc),
                "field": exc.field,
                "request_id": request_id_ctx.get(),
            },
        )

    @app.exception_handler(MissingCornerMass)
    async def missing_corner_mass_handler(request, exc: MissingCornerMass):
        # The caller asked for a quarter-car answer without saying what the corner weighs.
        # That is a missing input, not a server fault, and the field name travels so the
        # page can point at the box instead of showing a generic error.
        return JSONResponse(
            status_code=422,
            media_type="application/problem+json",
            content={
                "type": "https://suspensionlab.app/errors/missing-corner-mass",
                "title": "Vehicle mass inputs are missing",
                "status": 422,
                "detail": str(exc),
                "missing_inputs": list(exc.missing),
                "request_id": request_id_ctx.get(),
            },
        )

    @app.exception_handler(AppError)
    async def app_error_handler(request, exc: AppError):
        span = trace.get_current_span()
        request_id = request_id_ctx.get()
        if span and span.is_recording():
            span.record_exception(exc)
            span.set_status(trace.status.Status(trace.status.StatusCode.ERROR))
            span.set_attribute("error.type", exc.__class__.__name__)
            span.set_attribute("error.message", str(exc))
            span.set_attribute("request_id", request_id)
            
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "type": f"https://api.suspensionlab.com/errors/{exc.code}",
                "title": "Application Error",
                "status": exc.status_code,
                "detail": exc.message,
                "instance": request.url.path,
                "request_id": request_id
            },
            headers={"Content-Type": "application/problem+json"}
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request, exc: RequestValidationError):
        span = trace.get_current_span()
        request_id = request_id_ctx.get()

        # SL-REG-01: a 422 used to say only "Invalid request payload", so a
        # person who mistyped an email or used a domain the API refuses had no
        # field and no reason to act on. Every failure now names its field and
        # carries a sentence written for the person filling the form. The rules
        # themselves are untouched: only the explanation changed.
        explained = explain_all(exc.errors())
        cleaned_errors = []
        for item in explained:
            # Machine-readable shape kept from the old response (loc/type), plus
            # the field and the customer-facing sentence. `msg` is the plain
            # sentence, not the validator's own wording: the email validator
            # explains a refusal in internal terms, and that text must not reach
            # a caller. `input` is never echoed (Pass B): validation runs
            # pre-auth on some routes.
            cleaned_errors.append({
                "field": item["field"],
                "code": item["code"],
                "type": item["type"],
                "loc": item["loc"],
                "msg": item["msg"],
            })
        
        if span and span.is_recording():
            span.record_exception(exc)
            span.set_status(trace.status.Status(trace.status.StatusCode.ERROR))
            span.set_attribute("error.type", exc.__class__.__name__)
            span.set_attribute("error.message", str(cleaned_errors))
            span.set_attribute("request_id", request_id)
            
        return JSONResponse(
            status_code=422,
            content={
                "type": "https://api.suspensionlab.com/errors/validation_error",
                "title": "Validation Error",
                "status": 422,
                "detail": summarize(explained),
                "errors": cleaned_errors,
                "instance": request.url.path,
                "request_id": request_id
            },
            headers={"Content-Type": "application/problem+json"}
        )

    @app.exception_handler(404)
    async def not_found_handler(request, exc):
        span = trace.get_current_span()
        request_id = request_id_ctx.get()
        detail = getattr(exc, "detail", "Not found")
        if span and span.is_recording():
            span.record_exception(exc)
            span.set_status(trace.status.Status(trace.status.StatusCode.ERROR))
            span.set_attribute("error.type", exc.__class__.__name__)
            span.set_attribute("error.message", str(detail))
            span.set_attribute("request_id", request_id)
            
        return JSONResponse(
            status_code=404,
            content={
                "type": "https://api.suspensionlab.com/errors/not_found",
                "title": "Not Found",
                "status": 404,
                "detail": detail,
                "instance": request.url.path,
                "request_id": request_id
            },
            headers={"Content-Type": "application/problem+json"}
        )

    @app.exception_handler(500)
    async def server_error_handler(request, exc):
        span = trace.get_current_span()
        request_id = request_id_ctx.get()
        if span and span.is_recording():
            span.record_exception(exc)
            span.set_status(trace.status.Status(trace.status.StatusCode.ERROR))
            span.set_attribute("error.type", exc.__class__.__name__)
            span.set_attribute("error.message", str(exc))
            span.set_attribute("request_id", request_id)
            
        return JSONResponse(
            status_code=500,
            content={
                "type": "https://api.suspensionlab.com/errors/internal_error",
                "title": "Internal Server Error",
                "status": 500,
                "detail": "Internal server error",
                "instance": request.url.path,
                "request_id": request_id
            },
            headers={"Content-Type": "application/problem+json"}
        )
