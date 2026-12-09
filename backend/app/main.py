"""FastAPI application entrypoint for the MEMORY Enterprise AI Operating Platform."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import routes_admin, routes_ai, routes_auth, routes_knowledge, routes_notifications, routes_operations
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.security import SecurityHeadersMiddleware, SlidingWindowRateLimiter
from app.services.seed_data import seed_initial_company_data
from app.services.meeting_reminders import reminder_loop


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.ENVIRONMENT.lower() == "production":
        if settings.DATABASE_URL.startswith("sqlite"):
            raise RuntimeError("Production requires a durable DATABASE_URL (PostgreSQL recommended).")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_company_data(db)
    finally:
        db.close()
    reminder_task = asyncio.create_task(reminder_loop())
    try:
        yield
    finally:
        reminder_task.cancel()
        try:
            await reminder_task
        except asyncio.CancelledError:
            pass


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="Enterprise AI Company Operating & Memory Platform powered by FastAPI, CrewAI, and Qdrant.",
        lifespan=lifespan,
    )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(SlidingWindowRateLimiter, max_requests_per_minute=settings.RATE_LIMIT_PER_MINUTE)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    prefix = "/api/v1"
    app.include_router(routes_auth.router, prefix=prefix)
    app.include_router(routes_ai.router, prefix=prefix)
    app.include_router(routes_operations.router, prefix=prefix)
    app.include_router(routes_notifications.router, prefix=prefix)
    app.include_router(routes_knowledge.router, prefix=prefix)
    app.include_router(routes_admin.router, prefix=prefix)

    @app.get("/health")
    @app.get(f"{prefix}/health")
    def health():
        return {"status": "healthy", "service": settings.APP_NAME, "qdrant_mode": settings.QDRANT_MODE}

    return app


app = create_app()
