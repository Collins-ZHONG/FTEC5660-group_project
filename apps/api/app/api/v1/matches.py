"""POST /api/v1/matches —— A07 的对外接口。

路由只做三件事：解析请求、构建本次请求的内存上下文、把确定性错误映射成状态码。
导师对象在请求结束时随上下文一起释放，不写库、不写缓存、不写日志。
"""

from __future__ import annotations

import pathlib

from fastapi import APIRouter, Depends, HTTPException

from ... import faculty_extract, matching, source_reader
from ...schemas import MatchRequest, MatchResponse, QuestionnaireResponse, StudentProfile

router = APIRouter(prefix="/api/v1", tags=["matches"])

DATA_DIR = pathlib.Path(__file__).resolve().parents[4] / "data" / "profs_original"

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

    TODO: 学生画像与问卷改由 B 的 profiles 服务按认证上下文提供；
    这里暂时从请求内塞入的 stub 读取，用于 A/C 联调。
    """
    try:
        profiles, statements = source_reader.read_all(DATA_DIR)
    except source_reader.SourceReadError as e:                 # noqa: F841
        raise HTTPException(status_code=ERROR_STATUS.get(e.code, 503), detail=e.code) from e

    records, _report = faculty_extract.extract_all(profiles, statements)
    return matching.MatchContext(
        student=StudentProfile(student_id="stub", confirmed_facts=[]),
        questionnaire=QuestionnaireResponse(research_questions=[]),
        professors=records,
    )


@router.post("/matches", response_model=MatchResponse)
def create_matches(req: MatchRequest, ctx: matching.MatchContext = Depends(get_match_context)) -> MatchResponse:
    try:
        return matching.match(req, ctx)
    except matching.MatchError as e:
        raise HTTPException(status_code=ERROR_STATUS.get(e.code, 400), detail=f"{e.code}: {e.detail}") from e
