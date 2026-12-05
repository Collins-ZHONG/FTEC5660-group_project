"""POST /api/v1/matches —— A07 的对外接口。

路由只做三件事：解析请求、构建本次请求的内存上下文、把确定性错误映射成状态码。
导师对象在请求结束时随上下文一起释放，不写库、不写缓存、不写日志。
"""

from __future__ import annotations

import pathlib

from fastapi import APIRouter, Depends, HTTPException

from ... import faculty_extract, matching, source_reader
from ...demo import synthetic_student
from ...schemas import MatchRequest, MatchResponse

router = APIRouter(prefix="/api/v1", tags=["matches"])

DATA_DIR = pathlib.Path(__file__).resolve().parents[5] / "data" / "profs_original"

ERROR_STATUS = {
    "invalid_experience_id": 400,
    "research_question_not_found": 404,
    "unconfirmed_fact": 409,
    "source_version_stale": 409,
    "forbidden": 403,
    "source_dir_missing": 503,
    "source_dir_empty": 503,
}


def get_match_context() -> matching.MatchContext:
    """构建本次请求的内存上下文。

    TODO: 学生画像与问卷改由 B 的 profiles 服务按认证上下文提供。当前用合成学生
    让接口可以直接调用，便于 C 联调；合成数据不含任何真实个人信息。
    """
    try:
        profiles, statements = source_reader.read_all(DATA_DIR)
    except source_reader.SourceReadError as e:                 # noqa: F841
        raise HTTPException(status_code=ERROR_STATUS.get(e.code, 503), detail=e.code) from e

    records, _report = faculty_extract.extract_all(profiles, statements)
    student, questionnaire = synthetic_student()
    return matching.MatchContext(
        student=student,
        questionnaire=questionnaire,
        professors=records,
    )


@router.post("/matches", response_model=MatchResponse)
def create_matches(req: MatchRequest, ctx: matching.MatchContext = Depends(get_match_context)) -> MatchResponse:
    try:
        return matching.match(req, ctx)
    except matching.MatchError as e:
        raise HTTPException(status_code=ERROR_STATUS.get(e.code, 400), detail=f"{e.code}: {e.detail}") from e
