"""Synthetic checks for transient student JSON extraction, without API calls."""

import json
from pathlib import Path

import pytest

from apps.api.app.services import student_extract
from apps.api.app.services.resume_reader import blocks_from_text
from apps.api.app.student_schemas import (
    ExtractedFact,
    QuestionnaireFields,
    QuestionnaireInput,
    ResumeExtraction,
    StudentDocument,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_external_processing_requires_consent():
    with pytest.raises(PermissionError):
        student_extract.extract_resume(
            blocks_from_text("Course: Synthetic Data Methods"),
            deepseek_consent=False,
        )
    with pytest.raises(PermissionError):
        student_extract.extract_questionnaire("I want to apply for PhD.", deepseek_consent=False)


def test_resume_facts_are_source_checked_and_unconfirmed(monkeypatch):
    blocks = blocks_from_text(
        "Course: Synthetic Data Methods\nProject: Built a toy retrieval system using Python."
    )
    model_result = ResumeExtraction(facts=[
        ExtractedFact(
            kind="course",
            label="Synthetic Data Methods",
            source={"quote": "Synthetic Data Methods", "paragraph": 1},
            confidence="high",
        ),
        ExtractedFact(
            kind="experience",
            label="Invented outcome",
            source={"quote": "Improved retrieval by 90%", "paragraph": 2},
            confidence="medium",
        ),
    ])
    monkeypatch.setattr(student_extract, "_invoke_structured", lambda *_args: model_result)

    result = student_extract.extract_resume(blocks, deepseek_consent=True)

    assert len(result.facts) == 1
    assert result.facts[0].id == "fact-1"
    assert result.facts[0].confirmed is False
    assert "could not be verified" in result.warnings[0]


def test_questionnaire_free_text_is_normalized_to_json_fields(monkeypatch):
    fixture = json.loads((FIXTURES / "synthetic_questionnaire.json").read_text(encoding="utf-8"))
    extracted_fields = QuestionnaireFields.model_validate({
        key: fixture[key]
        for key in (
            "research_questions",
            "contact_purpose",
            "method_or_data_preferences",
            "exclusions",
            "warnings",
        )
    })
    captured = {}

    def fake_invoke(_prompt, _schema, values):
        captured.update(values)
        return extracted_fields

    monkeypatch.setattr(student_extract, "_invoke_structured", fake_invoke)
    raw_answers = (FIXTURES / "synthetic_questionnaire_answers.txt").read_text(encoding="utf-8")

    result = student_extract.extract_questionnaire(raw_answers, deepseek_consent=True)

    assert "How can synthetic records be searched reliably?" == result.research_questions[0].question
    assert result.research_questions[0].id == "question-1"
    assert result.contact_purpose == "PhD"
    assert result.questionnaire_complete is True
    assert result.missing_required_fields == []
    assert raw_answers.strip() in captured["answers"]


def test_incomplete_questionnaire_is_returned_with_missing_fields(monkeypatch):
    monkeypatch.setattr(
        student_extract,
        "_invoke_structured",
        lambda *_args: QuestionnaireFields(research_questions=[]),
    )

    result = student_extract.extract_questionnaire("I am still deciding.", deepseek_consent=True)

    assert result.questionnaire_complete is False
    assert "research_questions" in result.missing_required_fields
    assert "contact_purpose" in result.missing_required_fields


def test_exploration_mode_is_explicit_and_mutually_exclusive():
    questionnaire = QuestionnaireInput.model_validate({
        "research_questions": [{"question": "How to search?", "explanation": "Use synthetic records."}],
        "contact_purpose": "PhD",
    })
    exploration = StudentDocument(
        resume=ResumeExtraction(facts=[]),
        questionnaire=questionnaire,
        exploration_mode=True,
        resume_review_completed=True,
    )
    assert exploration.ready_for_matching is True

    with pytest.raises(ValueError, match="cannot select experiences"):
        StudentDocument(
            resume=ResumeExtraction(facts=[]),
            questionnaire=questionnaire,
            exploration_mode=True,
            selected_experience_fact_ids=["fact-1"],
        )


def test_questionnaire_does_not_contain_matching_mode_or_fact_selection():
    with pytest.raises(ValueError, match="Extra inputs are not permitted"):
        QuestionnaireInput.model_validate({"exploration_mode": True})
    with pytest.raises(ValueError, match="Extra inputs are not permitted"):
        QuestionnaireInput.model_validate({"selected_course_fact_ids": ["fact-1"]})


def test_full_pipeline_returns_json_without_writing_local_files(monkeypatch, tmp_path):
    def fake_invoke(_prompt, schema, _values):
        if schema is ResumeExtraction:
            return ResumeExtraction(facts=[
                ExtractedFact(
                    id="fact-1",
                    kind="experience",
                    label="Synthetic retrieval project",
                    source={"quote": "Built a toy retrieval system", "paragraph": 2},
                    confidence="high",
                ),
            ])
        return QuestionnaireFields.model_validate({
            "research_questions": [{
                "question": "How can synthetic records be searched reliably?",
                "explanation": "Study retrieval quality using invented datasets.",
            }],
            "contact_purpose": "PhD",
        })

    monkeypatch.setattr(student_extract, "_invoke_structured", fake_invoke)
    monkeypatch.chdir(tmp_path)

    document = student_extract.extract_student_document(
        blocks_from_text("Course: Synthetic Data Methods\nProject: Built a toy retrieval system."),
        "Research: How can synthetic records be searched reliably?\nPurpose: PhD",
        deepseek_consent=True,
    )
    encoded = document.model_dump_json()

    assert '"kind":"experience"' in encoded
    assert '"contact_purpose":"PhD"' in encoded
    assert '"exploration_mode":false' in encoded
    assert '"ready_for_matching":false' in encoded
    assert document.resume.facts[0].confirmed is False
    assert list(tmp_path.iterdir()) == []


def test_selected_experience_must_be_confirmed_resume_fact():
    resume = ResumeExtraction(facts=[
        ExtractedFact(
            id="fact-1",
            kind="experience",
            label="Synthetic project",
            source={"quote": "Built a toy retrieval system", "paragraph": 1},
            confidence="high",
        ),
    ])
    questionnaire = QuestionnaireInput.model_validate({
        "research_questions": [{"question": "How to search?", "explanation": "Use synthetic records."}],
        "contact_purpose": "PhD",
    })

    with pytest.raises(ValueError, match="confirmed experience facts"):
        StudentDocument(
            resume=resume,
            questionnaire=questionnaire,
            selected_experience_fact_ids=["fact-1"],
        )


def test_unsupported_format_has_clear_error(tmp_path):
    from apps.api.app.services.resume_reader import read_resume

    with pytest.raises(ValueError, match="Unsupported"):
        read_resume(tmp_path / "synthetic.rtf")
