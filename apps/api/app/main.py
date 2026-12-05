"""FastAPI application entry point: mounts only the matching route A owns.

Student data and draft routes are mounted by B and C; supervisor objects get no table and are never
persisted outside the request.
"""

from __future__ import annotations

from fastapi import FastAPI

from .api.v1.matches import router as matches_router

app = FastAPI(title="ResearchFit API", version="0.1.0")
app.include_router(matches_router)
