"""Transient student resume, profile, questionnaire, and session endpoints."""

from __future__ import annotations

import json
from collections.abc import Callable
from email.parser import BytesParser
from email.policy import default as email_policy
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from ...services import resume_reader, student_extract
from ...services.session_store import (
    SessionConflict,
    SessionNotFound,
    StudentSessionStore,
)
from ...student_schemas import (
    EXPERIENCE_ONLY_ID,
    ExtractedFact,
    ResearchQuestion,
    FactKind,
    QuestionnaireInput,
    ResumeExtraction,
    StudentDocument,
)
from .student_schemas import ProfileUpdateRequest, QuestionnaireUpdateRequest

router = APIRouter(prefix="/api/v1", tags=["students"])

SESSION_COOKIE_NAME = "researchfit_session"
SESSION_COOKIE_PATH = "/api/v1"
MAX_REQUEST_BYTES = 8 * 1024 * 1024
SUPPORTED_UPLOAD_EXTENSIONS = {".pdf", ".docx", ".txt"}


def get_session_store(request: Request) -> StudentSessionStore:
    return request.app.state.student_session_store


def _set_session_cookie(
    response: Response,
    request: Request,
    store: StudentSessionStore,
    session_id: str,
) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_id,
        max_age=store.ttl_seconds,
        path=SESSION_COOKIE_PATH,
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="lax",
    )


def _require_session_id(request: Request) -> str:
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_id:
        raise HTTPException(status_code=401, detail={"code": "session_required"})
    return session_id


def _touch_session(
    store: StudentSessionStore,
    session_id: str,
    updater: Callable[[StudentDocument], StudentDocument],
) -> StudentDocument:
    try:
        return store.update(session_id, updater)
    except SessionNotFound:
        raise HTTPException(status_code=410, detail={"code": "session_expired"}) from None


async def _read_limited_body(request: Request) -> bytes:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_REQUEST_BYTES:
                raise HTTPException(status_code=413, detail={"code": "upload_too_large"})
        except ValueError:
            raise HTTPException(status_code=400, detail={"code": "invalid_content_length"}) from None

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_REQUEST_BYTES:
            raise HTTPException(status_code=413, detail={"code": "upload_too_large"})
        chunks.append(chunk)
    return b"".join(chunks)


async def _read_resume_form(request: Request) -> tuple[str | None, bytes | None, str | None, bool]:
    content_type = request.headers.get("content-type", "")
    if not content_type.lower().startswith("multipart/form-data"):
        raise HTTPException(status_code=415, detail={"code": "multipart_required"})
    if "\r" in content_type or "\n" in content_type:
        raise HTTPException(status_code=400, detail={"code": "invalid_multipart"})

    body = await _read_limited_body(request)
    try:
        header = (
            f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("ascii")
        )
        message = BytesParser(policy=email_policy).parsebytes(header + body)
    except (UnicodeEncodeError, ValueError):
        raise HTTPException(status_code=400, detail={"code": "invalid_multipart"}) from None
    if not message.is_multipart():
        raise HTTPException(status_code=400, detail={"code": "invalid_multipart"})

    fields: dict[str, Any] = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if name not in {"file", "text", "deepseek_consent"}:
            raise HTTPException(status_code=422, detail={"code": "unexpected_form_field"})
        if name in fields:
            raise HTTPException(status_code=422, detail={"code": "duplicate_form_field"})

        payload = part.get_payload(decode=True) or b""
        if name == "file":
            fields[name] = (part.get_filename(), payload)
            continue
        try:
            fields[name] = payload.decode(part.get_content_charset() or "utf-8")
        except (LookupError, UnicodeDecodeError):
            raise HTTPException(status_code=422, detail={"code": "invalid_form_encoding"}) from None

    consent_value = str(fields.get("deepseek_consent", "false")).strip().lower()
    if consent_value not in {"true", "false", "1", "0", "yes", "no", "on", "off"}:
        raise HTTPException(status_code=422, detail={"code": "invalid_consent_value"})
    deepseek_consent = consent_value in {"true", "1", "yes", "on"}

    file_value = fields.get("file")
    text_value = fields.get("text")
    if file_value and text_value is not None:
        raise HTTPException(status_code=422, detail={"code": "provide_file_or_text"})
    if file_value:
        filename, content = file_value
        if not filename:
            raise HTTPException(status_code=422, detail={"code": "filename_required"})
        safe_filename = filename.replace("\\", "/").rsplit("/", 1)[-1]
        extension = Path(safe_filename).suffix.lower()
        if extension not in SUPPORTED_UPLOAD_EXTENSIONS:
            raise HTTPException(status_code=415, detail={"code": "unsupported_resume_format"})
        return safe_filename, content, None, deepseek_consent
    if text_value is not None:
        return None, None, text_value, deepseek_consent
    raise HTTPException(status_code=422, detail={"code": "resume_input_required"})


def _display_fact_text(fact: ExtractedFact) -> str:
    if fact.confirmed_text is not None:
        return fact.confirmed_text
    parts = [fact.label]
    for label, value in (
        ("Details", fact.details),
        ("Task", fact.task),
        ("Method", fact.method),
        ("Result", fact.result),
    ):
        if value and value not in parts:
            parts.append(f"{label}: {value}")
    return "\n".join(parts)


def _display_fact_location(fact: ExtractedFact) -> str:
    locator = []
    if fact.source.page is not None:
        locator.append(f"Page {fact.source.page}")
    if fact.source.paragraph is not None:
        locator.append(f"Paragraph {fact.source.paragraph}")
    locator.append(f'Source: "{fact.source.quote}"')
    return " · ".join(locator)


def _facts_response(extraction: ResumeExtraction) -> dict[str, Any]:
    return {
        "facts": [
            {
                "id": fact.id,
                "kind": fact.kind.value,
                "title": fact.label,
                "text": _display_fact_text(fact),
                "location": _display_fact_location(fact),
                "confirmed": fact.confirmed,
            }
            for fact in extraction.facts
        ],
        "warnings": extraction.warnings,
    }


def _document(
    *,
    resume: ResumeExtraction,
    questionnaire: QuestionnaireInput,
    selected_experience_fact_ids: list[str] | None = None,
    exploration_mode: bool = False,
    resume_review_completed: bool = False,
) -> StudentDocument:
    return StudentDocument(
        resume=resume,
        questionnaire=questionnaire,
        selected_experience_fact_ids=selected_experience_fact_ids or [],
        exploration_mode=exploration_mode,
        resume_review_completed=resume_review_completed,
    )


@router.post("/resumes")
async def create_resume(
    request: Request,
    response: Response,
) -> dict[str, Any]:
    store = get_session_store(request)
    filename, content, text, deepseek_consent = await _read_resume_form(request)
    if not deepseek_consent:
        raise HTTPException(status_code=403, detail={"code": "deepseek_consent_required"})

    try:
        if filename is not None:
            blocks = resume_reader.read_resume_bytes(filename, content or b"")
        else:
            blocks = resume_reader.blocks_from_text(text or "")
    except ValueError as exc:
        code = "unsupported_resume_format" if "Unsupported CV format" in str(exc) else "invalid_resume"
        status_code = 415 if code == "unsupported_resume_format" else 422
        raise HTTPException(status_code=status_code, detail={"code": code}) from None

    try:
        extraction = student_extract.extract_resume(blocks, deepseek_consent=True)
    except ValueError:
        raise HTTPException(status_code=422, detail={"code": "invalid_resume"}) from None
    except student_extract.StudentExtractionError:
        raise HTTPException(status_code=502, detail={"code": "resume_extraction_failed"}) from None

    document = _document(
        resume=extraction,
        questionnaire=QuestionnaireInput(),
    )
    old_session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if old_session_id:
        store.delete(old_session_id)
    session_id = store.create(document)
    _set_session_cookie(response, request, store, session_id)
    return _facts_response(extraction)


@router.patch("/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    store = get_session_store(request)
    session_id = _require_session_id(request)

    def apply(document: StudentDocument) -> StudentDocument:
        existing = {fact.id: fact for fact in document.resume.facts}
        updates = {fact.id: fact for fact in payload.facts}
        if len(updates) != len(payload.facts):
            raise HTTPException(status_code=422, detail={"code": "duplicate_fact_id"})
        if set(updates) != set(existing):
            raise HTTPException(status_code=400, detail={"code": "invalid_fact_id"})

        updated_facts = []
        for fact_id, update in updates.items():
            original = existing[fact_id]
            original_location = _display_fact_location(original)
            if update.location is not None and update.location != original_location:
                raise HTTPException(status_code=409, detail={"code": "source_location_mismatch"})
            if update.confirmed and not update.text.strip():
                raise HTTPException(status_code=422, detail={"code": "confirmed_fact_text_required"})
            updated_facts.append(
                ExtractedFact.model_validate(
                    {
                        **original.model_dump(),
                        "confirmed": update.confirmed,
                        "confirmed_text": update.text.strip() or None,
                    }
                )
            )

        resume = ResumeExtraction(facts=updated_facts, warnings=document.resume.warnings)
        return _document(
            resume=resume,
            questionnaire=QuestionnaireInput(),
            resume_review_completed=True,
        )

    updated = _touch_session(store, session_id, apply)
    _set_session_cookie(response, request, store, session_id)
    return _facts_response(updated.resume)


@router.put("/questionnaire")
async def update_questionnaire(
    payload: QuestionnaireUpdateRequest,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    store = get_session_store(request)
    session_id = _require_session_id(request)
    try:
        document, revision = store.snapshot(session_id)
    except SessionNotFound:
        raise HTTPException(status_code=410, detail={"code": "session_expired"}) from None
    if not document.resume_review_completed:
        raise HTTPException(status_code=409, detail={"code": "resume_review_required"})
    if not payload.experienceOnly and not payload.deepseek_consent:
        raise HTTPException(status_code=403, detail={"code": "deepseek_consent_required"})
    if payload.experienceOnly and (payload.questions or payload.rawAnswers or payload.explore or not payload.goal):
        raise HTTPException(422, detail={"code": "invalid_questionnaire"})
    if not payload.experienceOnly and bool(payload.questions) == bool(payload.rawAnswers):
        raise HTTPException(status_code=422, detail={"code": "provide_questions_or_raw_answers"})
    if payload.questions and payload.goal is None:
        raise HTTPException(status_code=422, detail={"code": "contact_purpose_required"})

    question_ids = [question.id for question in payload.questions]
    if EXPERIENCE_ONLY_ID in question_ids or len(set(question_ids)) != len(question_ids):
        raise HTTPException(status_code=422, detail={"code": "duplicate_question_id"})
    if any(not question.text.strip() for question in payload.questions):
        raise HTTPException(status_code=422, detail={"code": "research_question_required"})
    missing_background = [
        f"research_questions[{index}].explanation"
        for index, question in enumerate(payload.questions)
        if not question.detail.strip()
    ]
    if missing_background:
        raise HTTPException(status_code=422, detail={
            "code": "questionnaire_incomplete", "missing": missing_background,
        })
    selected_ids = payload.factIds
    if len(set(selected_ids)) != len(selected_ids):
        raise HTTPException(status_code=422, detail={"code": "duplicate_fact_id"})
    facts = {fact.id: fact for fact in document.resume.facts}
    for fact_id in selected_ids:
        fact = facts.get(fact_id)
        if fact is None or fact.kind != FactKind.EXPERIENCE:
            raise HTTPException(status_code=400, detail={"code": "invalid_experience_id"})
        if not fact.confirmed:
            raise HTTPException(status_code=409, detail={"code": "unconfirmed_fact"})
    if payload.explore and selected_ids:
        raise HTTPException(status_code=422, detail={"code": "explore_selection_conflict"})
    if not payload.explore and not selected_ids:
        raise HTTPException(status_code=422, detail={"code": "experience_selection_required"})

    if payload.experienceOnly:
        normalized = QuestionnaireInput(
            contact_purpose=payload.goal,
            research_questions=[ResearchQuestion(
                id=EXPERIENCE_ONLY_ID, question="按简历经历匹配", explanation="按简历经历匹配",
            )],
            method_or_data_preferences=(payload.methods or "").strip() or None,
            exclusions=(payload.exclusions or "").strip() or None,
        )
    if payload.questions:
        # Preserve the submitted explanation if normalization omits it.
        raw_answers = json.dumps({
            "ordered_questions": [question.model_dump() for question in payload.questions],
            "contact_purpose": payload.goal,
            "method_or_data_preferences": payload.methods,
            "exclusions": payload.exclusions,
        }, ensure_ascii=False)
    else:
        raw_answers = payload.rawAnswers or ""
    if not payload.experienceOnly:
        try:
            normalized = await run_in_threadpool(
                student_extract.extract_questionnaire,
                raw_answers,
                deepseek_consent=True,
                expected_question_ids=question_ids or None,
            )
        except student_extract.QuestionnaireStructureError:
            raise HTTPException(status_code=422, detail={"code": "question_set_changed"}) from None
        except ValueError:
            raise HTTPException(status_code=422, detail={"code": "invalid_questionnaire"}) from None
        except student_extract.StudentExtractionError:
            raise HTTPException(status_code=502, detail={"code": "questionnaire_extraction_failed"}) from None

    if payload.goal and normalized.contact_purpose != payload.goal:
        raise HTTPException(status_code=422, detail={"code": "contact_purpose_changed"})
    questionnaire = normalized
    if payload.questions:
        submitted_details = {q.id: q.detail.strip() for q in payload.questions}
        questionnaire = normalized.model_copy(update={
            "research_questions": [
                question.model_copy(update={
                    "explanation": (question.explanation or "").strip() or submitted_details[question.id],
                })
                for question in normalized.research_questions
            ],
            "method_or_data_preferences": (payload.methods or "").strip() or None,
            "exclusions": (payload.exclusions or "").strip() or None,
        })
    if questionnaire.missing_required_fields:
        raise HTTPException(status_code=422, detail={
            "code": "questionnaire_incomplete",
            "missing": questionnaire.missing_required_fields,
        })

    updated_document = _document(
        resume=document.resume,
        questionnaire=questionnaire,
        selected_experience_fact_ids=selected_ids,
        exploration_mode=payload.explore,
        resume_review_completed=document.resume_review_completed,
    )
    try:
        updated = store.replace(session_id, revision, updated_document)
    except SessionNotFound:
        raise HTTPException(status_code=410, detail={"code": "session_expired"}) from None
    except SessionConflict:
        raise HTTPException(status_code=409, detail={"code": "session_changed"}) from None
    _set_session_cookie(response, request, store, session_id)
    questionnaire = updated.questionnaire
    return {
        "questions": [
            {"id": question.id, "text": question.question, "detail": question.explanation or ""}
            for question in questionnaire.research_questions
        ],
        "factIds": updated.selected_experience_fact_ids,
        "goal": questionnaire.contact_purpose,
        "explore": updated.exploration_mode,
        "methods": questionnaire.method_or_data_preferences or "",
        "exclusions": questionnaire.exclusions or "",
        "questionnaire_complete": questionnaire.questionnaire_complete,
        "ready_for_matching": updated.ready_for_matching,
    }


@router.delete("/account/data", status_code=204)
def clear_account_data(
    request: Request,
    response: Response,
) -> Response:
    store = get_session_store(request)
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if session_id:
        store.delete(session_id)
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path=SESSION_COOKIE_PATH,
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="lax",
    )
    response.status_code = 204
    return response
