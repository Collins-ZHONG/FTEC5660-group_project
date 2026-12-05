"""FastAPI 应用入口：只挂载 A 负责的匹配路由。

学生数据与草稿路由由 B/C 负责挂载；导师对象不建表、不在进程外留存。
"""

from __future__ import annotations

from fastapi import FastAPI

from .api.v1.matches import router as matches_router

app = FastAPI(title="ResearchFit API", version="0.1.0")
app.include_router(matches_router)
