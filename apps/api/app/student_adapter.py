"""Convert a reviewed transient student document into A's matching contracts."""

from __future__ import annotations

import re

from .schemas import (
    MatchRequest,
    QuestionnaireResponse,
    ResearchQuestion,
    ResumeFact,
    StudentProfile,
)
from .student_schemas import EXPERIENCE_ONLY_ID, ExtractedFact, FactKind, StudentDocument


class StudentAdapterError(ValueError):
    """Deterministic validation failure without student text in the error message."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _split_items(value: str | None) -> list[str]:
    """Split explicit preference items while retaining their first-seen order."""
    if not value:
        return []
    items: list[str] = []
    seen: set[str] = set()
    for raw in re.split(r"[\n,，;；]+", value):
        item = raw.strip()
        key = item.casefold()
        if item and key not in seen:
            items.append(item)
            seen.add(key)
    return items


def _experience_text(fact: ExtractedFact) -> str:
    if fact.confirmed_text is not None:
        text = fact.confirmed_text.strip()
        if not text:
            raise StudentAdapterError("confirmed_experience_text_required")
        return text
    parts = [fact.label.strip()]
    for name, value in (
        ("Task", fact.task),
        ("Method", fact.method),
        ("Result", fact.result),
    ):
        if value and value.strip():
            parts.append(f"{name}: {value.strip()}")
    text = "\n".join(part for part in parts if part)
    if not text:
        raise StudentAdapterError("confirmed_experience_text_required")
    return text


def _validate_document(document: StudentDocument) -> None:
    if not document.resume_review_completed:
        raise StudentAdapterError("resume_review_required")
    if not document.questionnaire.questionnaire_complete:
        raise StudentAdapterError("questionnaire_incomplete")

    questions = document.questionnaire.research_questions
    question_ids = [question.id.strip() for question in questions]
    if not 1 <= len(questions) <= 3 or any(not question_id for question_id in question_ids):
        raise StudentAdapterError("invalid_question_id")
    if len(set(question_ids)) != len(question_ids):
        raise StudentAdapterError("duplicate_question_id")
    if any(not question.question.strip() or not (question.explanation or "").strip() for question in questions):
        raise StudentAdapterError("questionnaire_incomplete")

    selected_ids = document.selected_experience_fact_ids
    if len(set(selected_ids)) != len(selected_ids):
        raise StudentAdapterError("duplicate_experience_id")
    if document.exploration_mode:
        if selected_ids:
            raise StudentAdapterError("explore_selection_conflict")
    elif not selected_ids:
        raise StudentAdapterError("experience_selection_required")

    facts_by_id = {fact.id: fact for fact in document.resume.facts}
    if len(facts_by_id) != len(document.resume.facts):
        raise StudentAdapterError("duplicate_fact_id")
    for fact_id in selected_ids:
        fact = facts_by_id.get(fact_id)
        if fact is None or fact.kind is not FactKind.EXPERIENCE:
            raise StudentAdapterError("invalid_experience_id")
        if not fact.confirmed:
            raise StudentAdapterError("unconfirmed_fact")
        _experience_text(fact)


def to_matching_inputs(
    document: StudentDocument,
    session_id: str,
) -> tuple[StudentProfile, QuestionnaireResponse]:
    """Produce A's student and questionnaire objects from one reviewed session."""
    _validate_document(document)
    if not session_id.strip():
        raise StudentAdapterError("session_id_required")

    student = StudentProfile(
        student_id=session_id,
        confirmed_facts=[
            ResumeFact(fact_id=fact.id, text=_experience_text(fact), confirmed=True)
            for fact in document.resume.facts
            if fact.kind is FactKind.EXPERIENCE and fact.confirmed
        ],
    )
    questionnaire = QuestionnaireResponse(
        research_questions=[
            ResearchQuestion(
                question_id=question.id,
                text=f"{question.question.strip()}\n{question.explanation.strip()}",
                priority=index,
            )
            for index, question in enumerate(document.questionnaire.research_questions, 1)
        ],
        purpose={"PhD": "phd", "MPhil": "mphil", "RA": "ra"}[
            document.questionnaire.contact_purpose
        ],
        method_preferences=_split_items(document.questionnaire.method_or_data_preferences),
        exclude_topics=_split_items(document.questionnaire.exclusions),
    )
    return student, questionnaire


def to_match_request(
    document: StudentDocument,
    requested_question_id: str,
    exclude_topics: list[str] | None = None,
) -> MatchRequest:
    """Build A's request from server-held choices; never infer exploration mode."""
    _validate_document(document)
    if requested_question_id not in {
        question.id for question in document.questionnaire.research_questions
    }:
        raise StudentAdapterError("research_question_not_found")

    stored_exclusions = _split_items(document.questionnaire.exclusions)
    if exclude_topics is not None and exclude_topics != stored_exclusions:
        raise StudentAdapterError("exclude_topics_mismatch")
    return MatchRequest(
        research_question_id=requested_question_id,
        selected_experience_ids=(
            [] if document.exploration_mode else list(document.selected_experience_fact_ids)
        ),
        mode="explore" if document.exploration_mode else "normal",
        experience_only=requested_question_id == EXPERIENCE_ONLY_ID,
        exclude_topics=stored_exclusions,
    )
