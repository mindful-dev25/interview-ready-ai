from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.dependencies import all_llm_clients
from app.api.input_limits import RequestSizeLimitMiddleware, validation_error_handler
from app.api.routes import router
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    # Release the pooled LLM connections on shutdown.
    for client in all_llm_clients():
        await client.aclose()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Claude-backed RAG API for interview preparation.",
        lifespan=lifespan,
    )

    # Added before CORS, which then wraps it, so the browser may read the size error too.
    app.add_middleware(RequestSizeLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.include_router(router, prefix="/api")
    return app


app = create_app()
