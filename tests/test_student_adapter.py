"""Synthetic B-to-A contract checks without an HTTP service or external model."""

import pytest

from apps.api.app import matching
from apps.api.app.schemas import ProfessorRecord, RecruitmentStatus, ResearchChunk
from apps.api.app.services.session_store import SessionNotFound, StudentSessionStore
from apps.api.app.student_adapter import (
    StudentAdapterError,
    to_match_request,
    to_matching_inputs,
)
from apps.api.app.student_schemas import (
    ExtractedFact,
    QuestionnaireInput,
    ResumeExtraction,
    StudentDocument,
)


def _document(*, explore=False, selected=None, reviewed=True, purpose="PhD"):
    return StudentDocument(
        resume=ResumeExtraction(facts=[
            ExtractedFact(
                id="fact-1", kind="experience", label="Synthetic graph retrieval",
                task="Built a graph retrieval prototype", method="Python",
                source={"quote": "Built a graph retrieval prototype", "paragraph": 1},
                confidence="high", confirmed=True,
                confirmed_text="I built a synthetic graph retrieval prototype.",
            ),
            ExtractedFact(
                id="fact-2", kind="experience", label="Another synthetic project",
                source={"quote": "Another synthetic project", "paragraph": 2},
                confidence="high", confirmed=False,
            ),
            ExtractedFact(
                id="fact-3", kind="course", label="Synthetic Data Methods",
                source={"quote": "Synthetic Data Methods", "paragraph": 3},
                confidence="high", confirmed=True,
            ),
        ]),
        questionnaire=QuestionnaireInput(
            research_questions=[
                {"id": "q2", "question": "How can graph retrieval improve?", "explanation": "Study synthetic records."},
                {"id": "q1", "question": "How can databases scale?", "explanation": "Study query throughput."},
            ],
            contact_purpose=purpose,
            method_or_data_preferences="Python; graph, python",
            exclusions="blockchain; database，BLOCKCHAIN",
        ),
        selected_experience_fact_ids=selected if selected is not None else ([] if explore else ["fact-1"]),
        exploration_mode=explore,
        resume_review_completed=reviewed,
    )


def _professor():
    quote = "Graph retrieval and synthetic data research"
    return ProfessorRecord(
        supervisor_id="synthetic-prof-1",
        display_name="Synthetic Professor",
        institution="Synthetic University",
        department="Computer Science",
        profile_url="https://example.test/synthetic-professor",
        normalized_profile_url="example.test/synthetic-professor",
        research_chunks=[ResearchChunk(
            chunk_id="synthetic-chunk-1", quote=quote,
            char_start=0, char_end=len(quote),
            source_url="https://example.test/synthetic-professor",
            source_version="test-v1",
        )],
        extraction_depth="fact_extract",
        rights_status="quote_ok",
        recruitment=RecruitmentStatus(state="unknown", checked_at="2026-01-01"),
        review_status="approved",
    )


@pytest.mark.parametrize("purpose,expected", [
    ("PhD", "phd"), ("MPhil", "mphil"), ("RA", "ra"),
])
def test_adapter_maps_confirmed_experiences_questions_and_preferences(purpose, expected):
    document = _document(purpose=purpose)

    student, questionnaire = to_matching_inputs(document, "server-session-1")
    request = to_match_request(document, "q2", ["blockchain", "database"])

    assert student.student_id == "server-session-1"
    assert [(fact.fact_id, fact.text) for fact in student.confirmed_facts] == [
        ("fact-1", "I built a synthetic graph retrieval prototype."),
    ]
    assert [question.question_id for question in questionnaire.research_questions] == ["q2", "q1"]
    assert [question.priority for question in questionnaire.research_questions] == [1, 2]
    assert questionnaire.research_questions[0].text == (
        "How can graph retrieval improve?\nStudy synthetic records."
    )
    assert questionnaire.purpose == expected
    assert questionnaire.method_preferences == ["Python", "graph"]
    assert questionnaire.exclude_topics == ["blockchain", "database"]
    assert request.mode == "normal"
    assert request.selected_experience_ids == ["fact-1"]
    assert request.exclude_topics == ["blockchain", "database"]


def test_normal_mode_runs_real_matching_service_and_recomputes_scores():
    document = _document().model_copy(deep=True)
    document.questionnaire.exclusions = None
    student, questionnaire = to_matching_inputs(document, "server-session-2")
    request = to_match_request(document, "q2")

    response = matching.match(
        request,
        matching.MatchContext(student=student, questionnaire=questionnaire, professors=[_professor()]),
    )

    assert response.mode == "normal"
    assert len(response.results) == 1
    result = response.results[0]
    assert result.E is not None and result.I is not None
    assert result.S == pytest.approx(round(0.7 * result.E + 0.3 * result.I, 4))
    assert {edge.student_input_id for edge in result.evidence} == {"q2", "fact-1"}


def test_explore_mode_uses_intent_only_with_no_experience_edges():
    document = _document(explore=True).model_copy(deep=True)
    document.questionnaire.exclusions = None
    student, questionnaire = to_matching_inputs(document, "server-session-3")
    request = to_match_request(document, "q2")

    response = matching.match(
        request,
        matching.MatchContext(student=student, questionnaire=questionnaire, professors=[_professor()]),
    )

    assert request.selected_experience_ids == []
    assert response.mode == "explore"
    assert response.results[0].E is None
    assert response.results[0].S == response.results[0].I
    assert {edge.student_input_type for edge in response.results[0].evidence} == {"research_question"}


def test_two_confirmed_experiences_keep_selected_order_and_unedited_text():
    document = _document().model_copy(deep=True)
    document.resume.facts[1].confirmed = True
    document.selected_experience_fact_ids = ["fact-2", "fact-1"]

    student, _questionnaire = to_matching_inputs(document, "server-session-5")
    request = to_match_request(document, "q1")

    assert request.selected_experience_ids == ["fact-2", "fact-1"]
    assert student.confirmed_facts[1].text == "Another synthetic project"
    assert all(fact.fact_id != "fact-3" for fact in student.confirmed_facts)


def test_stored_exclusion_filters_supervisor_without_changing_score_logic():
    document = _document().model_copy(deep=True)
    document.questionnaire.exclusions = "graph"
    student, questionnaire = to_matching_inputs(document, "server-session-6")
    request = to_match_request(document, "q2")

    response = matching.match(
        request,
        matching.MatchContext(student=student, questionnaire=questionnaire, professors=[_professor()]),
    )

    assert request.exclude_topics == ["graph"]
    assert response.results == []


@pytest.mark.parametrize("change,code", [
    ({"resume_review_completed": False}, "resume_review_required"),
    ({"selected_experience_fact_ids": []}, "experience_selection_required"),
    ({"selected_experience_fact_ids": ["fact-3"]}, "invalid_experience_id"),
    ({"selected_experience_fact_ids": ["fact-2"]}, "unconfirmed_fact"),
    ({"selected_experience_fact_ids": ["missing"]}, "invalid_experience_id"),
    ({"exploration_mode": True}, "explore_selection_conflict"),
])
def test_adapter_rejects_invalid_review_and_selection(change, code):
    # model_copy(update=...) bypasses StudentDocument's validator to exercise the adapter boundary.
    document = _document().model_copy(update=change)
    with pytest.raises(StudentAdapterError) as error:
        to_match_request(document, "q2")
    assert error.value.code == code


def test_adapter_rejects_unknown_question_and_filter_override():
    document = _document()
    with pytest.raises(StudentAdapterError) as error:
        to_match_request(document, "not-in-session")
    assert error.value.code == "research_question_not_found"
    with pytest.raises(StudentAdapterError) as error:
        to_match_request(document, "q2", ["injected-topic"])
    assert error.value.code == "exclude_topics_mismatch"


def test_adapter_rejects_duplicate_question_ids():
    document = _document().model_copy(deep=True)
    document.questionnaire.research_questions[1].id = "q2"
    with pytest.raises(StudentAdapterError) as error:
        to_matching_inputs(document, "server-session-4")
    assert error.value.code == "duplicate_question_id"


def test_adapter_rejects_missing_question_explanation():
    document = _document().model_copy(deep=True)
    document.questionnaire.research_questions[0].explanation = None
    with pytest.raises(StudentAdapterError) as error:
        to_match_request(document, "q2")
    assert error.value.code == "questionnaire_incomplete"


def test_expired_session_never_reaches_adapter():
    now = [0.0]
    store = StudentSessionStore(ttl_seconds=5, clock=lambda: now[0])
    session_id = store.create(_document())
    now[0] = 6.0
    with pytest.raises(SessionNotFound):
        store.read(session_id)
