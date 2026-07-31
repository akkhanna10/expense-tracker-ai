"""FastAPI application entrypoint."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from expensetracker import __version__, models
from expensetracker.config import settings
from expensetracker.database import engine, init_db
from expensetracker.routers import (
    analytics,
    auth,
    budgets,
    categories,
    chat,
    predict,
    transactions,
)
from expensetracker.schemas import HealthResponse
from expensetracker.services import llm

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("expensetracker")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.auto_create_tables:
        init_db()
        logger.info("Database tables ensured (auto_create_tables=true)")
    logger.info("%s started (v%s)", settings.app_name, __version__)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "Track daily and monthly expenses, manage budgets, analyze spending habits, "
            "predict future expenses, and chat with an intelligent assistant."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        with engine.connect():
            pass
        return HealthResponse(
            status="ok",
            version=__version__,
            database="sqlite" if settings.is_sqlite else "postgres",
            llm_available=llm.is_available(),
        )

    prefix = settings.api_v1_prefix
    app.include_router(auth.router, prefix=prefix)
    app.include_router(categories.router, prefix=prefix)
    app.include_router(transactions.router, prefix=prefix)
    app.include_router(budgets.router, prefix=prefix)
    app.include_router(analytics.router, prefix=prefix)
    app.include_router(predict.router, prefix=prefix)
    app.include_router(chat.router, prefix=prefix)

    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    if frontend_dir.is_dir():
        app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
    else:
        logger.warning("frontend/ directory not found; skipping static file mount")
    return app


app = create_app()

__all__ = ["app", "create_app", "models"]
