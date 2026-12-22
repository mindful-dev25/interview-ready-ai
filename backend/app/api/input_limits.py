"""Turn away oversized requests, with a message the frontend can show."""

from fastapi import HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.services.resume_pdf import MAX_RESUME_PDF_BYTES

# The largest valid request is a resume PDF; the rest is room for the form data around it.
MAX_REQUEST_BYTES = MAX_RESUME_PDF_BYTES + 1024 * 1024
_TOO_LARGE = f"The request is larger than {MAX_REQUEST_BYTES // (1024 * 1024)} MB."


class RequestSizeLimitMiddleware:
    """Answer 413 to a request body over ``MAX_REQUEST_BYTES``.

    FastAPI reads the whole body into memory, or an upload into a temporary file, before a route or
    a field limit is reached, so without this one request could fill either.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > MAX_REQUEST_BYTES:
            await JSONResponse({"detail": _TOO_LARGE}, status_code=413)(scope, receive, send)
            return

        received = 0

        # A chunked request declares no length, so what arrives is counted as well.
        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > MAX_REQUEST_BYTES:
                raise HTTPException(status_code=413, detail=_TOO_LARGE)
            return message

        await self.app(scope, counting_receive, send)


async def validation_error_handler(request: Request, exc: RequestValidationError) -> Response:
    """Explain text that is too long in one sentence; leave other errors in FastAPI's own format.

    FastAPI's format is a list the frontend cannot show, and it repeats the whole rejected text.
    """
    for error in exc.errors():
        if error["type"] == "string_too_long":
            field = str(error["loc"][-1]).replace("_", " ")
            limit = error["ctx"]["max_length"]
            return JSONResponse(
                {"detail": f"Too long: {field} can have at most {limit:,} characters."}, status_code=422
            )
    return await request_validation_exception_handler(request, exc)
