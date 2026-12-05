"""POST /api/v1/matches -- the external interface for A07.

The route does three things: parse the request, build the in-memory context for this request, and map
deterministic failures to status codes. Supervisor objects are released with the context when the
request ends; nothing is written to a database, a cache or a log.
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
    """Build the in-memory context for one request.

    TODO: student profile and questionnaire should come from B's profiles service via the auth
    context. For now the synthetic student makes the endpoint callable so C can integrate; the
    synthetic data contains no real personal information.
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
