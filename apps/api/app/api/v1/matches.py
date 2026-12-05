"""Match the current reviewed student session against request-local supervisor records."""

from __future__ import annotations

import pathlib

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ... import faculty_extract, matching, source_reader
from ...schemas import MatchResponse
from ...services.session_store import SessionConflict, SessionNotFound
from ...student_adapter import StudentAdapterError, to_match_request, to_matching_inputs
from ...student_schemas import StudentDocument
from .students import SESSION_COOKIE_NAME, _set_session_cookie, get_session_store

router = APIRouter(prefix="/api/v1", tags=["matches"])

DATA_DIR = pathlib.Path(__file__).resolve().parents[5] / "data" / "profs_original"

ERROR_STATUS = {
    "invalid_experience_id": 400,
    "research_question_not_found": 404,
    "unconfirmed_fact": 409,
    "resume_review_required": 409,
    "questionnaire_incomplete": 409,
    "source_version_stale": 409,
    "forbidden": 403,
    "source_dir_missing": 503,
    "source_dir_empty": 503,
}


class MatchPageRequest(BaseModel):
    """Only the active question is client-selected at match time."""

    model_config = ConfigDict(extra="forbid")

    questionId: str = Field(min_length=1, max_length=128)


def get_match_context(document: StudentDocument, session_id: str) -> matching.MatchContext:
    """Build A's in-memory context from this session and the read-only supervisor corpus."""
    student, questionnaire = to_matching_inputs(document, session_id)
    try:
        profiles, statements = source_reader.read_all(DATA_DIR)
    except source_reader.SourceReadError as error:
        raise HTTPException(
            status_code=ERROR_STATUS.get(error.code, 503), detail={"code": error.code}
        ) from None

    records, _report = faculty_extract.extract_all(profiles, statements)
    return matching.MatchContext(
        student=student,
        questionnaire=questionnaire,
        professors=records,
    )


@router.post("/matches", response_model=MatchResponse)
def create_matches(payload: MatchPageRequest, request: Request, response: Response) -> MatchResponse:
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_id:
        raise HTTPException(status_code=401, detail={"code": "session_required"})

    store = get_session_store(request)
    try:
        document, revision = store.snapshot(session_id)
    except SessionNotFound:
        raise HTTPException(status_code=410, detail={"code": "session_expired"}) from None

    try:
        match_request = to_match_request(document, payload.questionId)
        context = get_match_context(document, session_id)
        result = matching.match(match_request, context)
    except StudentAdapterError as error:
        raise HTTPException(
            status_code=ERROR_STATUS.get(error.code, 422), detail={"code": error.code}
        ) from None
    except matching.MatchError as error:
        raise HTTPException(
            status_code=ERROR_STATUS.get(error.code, 400), detail={"code": error.code}
        ) from None

    try:
        store.check_revision(session_id, revision)
    except SessionNotFound:
        raise HTTPException(status_code=410, detail={"code": "session_expired"}) from None
    except SessionConflict:
        raise HTTPException(status_code=409, detail={"code": "session_changed"}) from None

    _set_session_cookie(response, request, store, session_id)
    return result
