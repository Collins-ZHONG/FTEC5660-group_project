"""FastAPI entry point for matching and transient student input routes."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api.v1.drafts import router as drafts_router
from .api.v1.matches import router as matches_router
from .api.v1.students import router as students_router
from .services.session_store import StudentSessionStore


async def _expire_idle_sessions(app: FastAPI) -> None:
    while True:
        await asyncio.sleep(30)
        app.state.student_session_store.expire()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    cleanup_task = asyncio.create_task(_expire_idle_sessions(app))
    try:
        yield
    finally:
        cleanup_task.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup_task


app = FastAPI(title="ResearchFit API", version="0.1.0", lifespan=lifespan)
app.state.student_session_store = StudentSessionStore()
app.include_router(matches_router)
app.include_router(students_router)
app.include_router(drafts_router)
app.mount("/app", StaticFiles(directory=Path(__file__).resolve().parents[2] / "web", html=True), name="web")
