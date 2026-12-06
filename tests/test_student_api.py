"""Synthetic HTTP tests for transient student input and consent handling."""

import json
from io import BytesIO

import pytest
from docx import Document
from fastapi.testclient import TestClient

from apps.api.app.api.v1.students import SESSION_COOKIE_NAME
from apps.api.app.main import app
from apps.api.app.services import student_extract
from apps.api.app.services.resume_reader import read_resume_bytes
from apps.api.app.services.session_store import (
    SessionConflict,
    SessionNotFound,
    StudentSessionStore,
)
from apps.api.app.student_schemas import (
    ExtractedFact,
    QuestionnaireFields,
    ResumeExtraction,
)

CV_TEXT = "Project: Built retrieval model for synthetic records."


@pytest.fixture
def client():
    original_store = app.state.student_session_store
    store = StudentSessionStore(ttl_seconds=120)
    app.state.student_session_store = store
    with TestClient(app) as test_client:
        yield test_client, store
    store.clear()
    app.state.student_session_store = original_store


def _fake_resume_extraction(_prompt, schema, values):
    if schema is ResumeExtraction:
        return ResumeExtraction(facts=[
            ExtractedFact(
                kind="experience",
                label="Synthetic retrieval project",
                task="Built retrieval model",
                source={"quote": "Built retrieval model for synthetic records", "paragraph": 1},
                confidence="high",
            ),
        ])
    data = json.loads(values["answers"])
    return QuestionnaireFields.model_validate({
        "research_questions": [
            {"id": q["id"], "question": q["text"], "explanation": q["detail"] or None}
            for q in data["ordered_questions"]
        ],
        "contact_purpose": data["contact_purpose"],
    })


def _upload(client: TestClient, *, consent: str = "true"):
    return client.post(
        "/api/v1/resumes",
        data={"deepseek_consent": consent},
        files={"file": ("synthetic.txt", CV_TEXT.encode("utf-8"), "text/plain")},
    )


def test_resume_upload_requires_consent_before_model_call(monkeypatch, client):
    test_client, _store = client
    calls = []
    monkeypatch.setattr(student_extract, "_invoke_structured", lambda *_args: calls.append(True))

    response = _upload(test_client, consent="false")

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "deepseek_consent_required"
    assert calls == []
    assert SESSION_COOKIE_NAME not in test_client.cookies


def test_synthetic_resume_flows_through_http_and_remains_in_memory(monkeypatch, tmp_path, client):
    test_client, store = client
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(student_extract, "_invoke_structured", _fake_resume_extraction)

    response = _upload(test_client)

    assert response.status_code == 200
    assert response.json()["facts"] == [{
        "id": "fact-1",
        "kind": "experience",
        "title": "Synthetic retrieval project",
        "text": "Synthetic retrieval project\nTask: Built retrieval model",
        "location": 'Paragraph 1 · Source: "Built retrieval model for synthetic records"',
        "confirmed": False,
    }]
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/api/v1" in cookie
    assert list(tmp_path.iterdir()) == []

    session_id = test_client.cookies.get(SESSION_COOKIE_NAME)
    assert session_id
    document = store.read(session_id)
    assert document.resume_review_completed is False
    assert document.ready_for_matching is False


def test_docx_resume_upload_flows_through_http_without_writing_files(monkeypatch, tmp_path, client):
    test_client, store = client
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(student_extract, "_invoke_structured", _fake_resume_extraction)
    doc = Document()
    doc.add_paragraph(CV_TEXT)
    buffer = BytesIO()
    doc.save(buffer)

    response = test_client.post(
        "/api/v1/resumes",
        data={"deepseek_consent": "true"},
        files={"file": (
            "synthetic.docx",
            buffer.getvalue(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )},
    )

    assert response.status_code == 200
    assert response.json()["facts"][0]["id"] == "fact-1"
    assert response.json()["facts"][0]["location"].startswith("Paragraph 1")
    assert store.read(test_client.cookies.get(SESSION_COOKIE_NAME)).resume.facts[0].confirmed is False
    assert list(tmp_path.iterdir()) == []


def test_profile_update_preserves_source_and_questionnaire_is_validated(monkeypatch, client):
    test_client, store = client
    monkeypatch.setattr(student_extract, "_invoke_structured", _fake_resume_extraction)
    assert _upload(test_client).status_code == 200

    before_review = test_client.put("/api/v1/questionnaire", json={
        "questions": [{"id": "q1", "text": "How can retrieval be improved?", "detail": "Study synthetic records."}],
        "factIds": ["fact-1"],
        "goal": "PhD",
        "explore": False,
    })
    assert before_review.status_code == 409
    assert before_review.json()["detail"]["code"] == "resume_review_required"

    profile = test_client.patch("/api/v1/profile", json={"facts": [{
        "id": "fact-1",
        "text": "I built a retrieval model for a synthetic dataset.",
        "location": 'Paragraph 1 · Source: "Built retrieval model for synthetic records"',
        "confirmed": True,
    }]})
    assert profile.status_code == 200
    assert profile.json()["facts"][0]["confirmed"] is True

    session_id = test_client.cookies.get(SESSION_COOKIE_NAME)
    document = store.read(session_id)
    fact = document.resume.facts[0]
    assert fact.confirmed_text == "I built a retrieval model for a synthetic dataset."
    assert fact.source.quote == "Built retrieval model for synthetic records"
    assert document.resume_review_completed is True

    incomplete = test_client.put("/api/v1/questionnaire", json={
        "questions": [{"id": "q1", "text": "How can retrieval be improved?", "detail": ""}],
        "factIds": ["fact-1"],
        "goal": "PhD",
        "explore": False,
        "deepseek_consent": True,
    })
    assert incomplete.status_code == 422
    assert incomplete.json()["detail"]["code"] == "questionnaire_incomplete"

    def omits_repeated_background(prompt, schema, values):
        result = _fake_resume_extraction(prompt, schema, values)
        return result.model_copy(update={
            "research_questions": [
                question.model_copy(update={"explanation": None})
                for question in result.research_questions
            ],
        })

    monkeypatch.setattr(student_extract, "_invoke_structured", omits_repeated_background)

    questionnaire = test_client.put("/api/v1/questionnaire", json={
        "questions": [{"id": "q1", "text": "How can retrieval be improved?", "detail": "Study synthetic records."}],
        "factIds": ["fact-1"],
        "goal": "PhD",
        "explore": False,
        "methods": "Controlled evaluation",
        "exclusions": "No real personal records",
        "deepseek_consent": True,
    })
    assert questionnaire.status_code == 200
    assert questionnaire.json()["ready_for_matching"] is True
    assert questionnaire.json()["questions"][0]["id"] == "q1"
    assert questionnaire.json()["questions"][0]["detail"] == "Study synthetic records."


def test_profile_rejects_forged_or_changed_source_ids(monkeypatch, client):
    test_client, _store = client
    monkeypatch.setattr(student_extract, "_invoke_structured", _fake_resume_extraction)
    assert _upload(test_client).status_code == 200

    changed_source = test_client.patch("/api/v1/profile", json={"facts": [{
        "id": "fact-1",
        "text": "Synthetic project",
        "location": "Paragraph 99 · Source: forged",
        "confirmed": True,
    }]})
    assert changed_source.status_code == 409
    assert changed_source.json()["detail"]["code"] == "source_location_mismatch"

    forged_fact = test_client.patch("/api/v1/profile", json={"facts": [{
        "id": "client-added-fact",
        "text": "Invented experience",
        "confirmed": True,
    }]})
    assert forged_fact.status_code == 400
    assert forged_fact.json()["detail"]["code"] == "invalid_fact_id"


def test_exploration_and_normal_selection_are_mutually_exclusive(monkeypatch, client):
    test_client, _store = client
    monkeypatch.setattr(student_extract, "_invoke_structured", _fake_resume_extraction)
    assert _upload(test_client).status_code == 200
    assert test_client.patch("/api/v1/profile", json={"facts": [{
        "id": "fact-1",
        "text": "Synthetic project",
        "confirmed": True,
    }]}).status_code == 200

    conflicting = test_client.put("/api/v1/questionnaire", json={
        "questions": [{"id": "q1", "text": "How can retrieval be improved?", "detail": "Study synthetic records."}],
        "factIds": ["fact-1"],
        "goal": "PhD",
        "explore": True,
        "deepseek_consent": True,
    })
    assert conflicting.status_code == 422
    assert conflicting.json()["detail"]["code"] == "explore_selection_conflict"

    explored = test_client.put("/api/v1/questionnaire", json={
        "questions": [{"id": "q1", "text": "How can retrieval be improved?", "detail": "Study synthetic records."}],
        "factIds": [],
        "goal": "PhD",
        "explore": True,
        "deepseek_consent": True,
    })
    assert explored.status_code == 200
    assert explored.json()["ready_for_matching"] is True


def test_questionnaire_requires_separate_consent_and_preserves_session(monkeypatch, client):
    test_client, store = client
    monkeypatch.setattr(student_extract, "_invoke_structured", _fake_resume_extraction)
    assert _upload(test_client).status_code == 200
    assert test_client.patch("/api/v1/profile", json={"facts": [{
        "id": "fact-1", "text": "Synthetic project", "confirmed": True,
    }]}).status_code == 200
    session_id = test_client.cookies.get(SESSION_COOKIE_NAME)
    calls = []
    monkeypatch.setattr(student_extract, "_invoke_structured", lambda *_args: calls.append(True))

    rejected = test_client.put("/api/v1/questionnaire", json={
        "questions": [{"id": "q1", "text": "How can retrieval improve?", "detail": "Synthetic data."}],
        "factIds": ["fact-1"], "goal": "PhD", "explore": False,
    })

    assert rejected.status_code == 403
    assert rejected.json()["detail"]["code"] == "deepseek_consent_required"
    assert calls == []
    assert store.read(session_id).questionnaire.research_questions == []


def test_raw_questionnaire_answers_are_ai_normalized(monkeypatch, client):
    test_client, store = client
    monkeypatch.setattr(student_extract, "_invoke_structured", _fake_resume_extraction)
    assert _upload(test_client).status_code == 200
    assert test_client.patch("/api/v1/profile", json={"facts": [{
        "id": "fact-1", "text": "Synthetic project", "confirmed": True,
    }]}).status_code == 200
    captured = {}

    def fake_questionnaire(_prompt, schema, values):
        assert schema is QuestionnaireFields
        captured.update(values)
        return QuestionnaireFields.model_validate({
            "research_questions": [{
                "question": "How can retrieval improve?",
                "explanation": "Study synthetic records.",
            }],
            "contact_purpose": "PhD",
        })

    monkeypatch.setattr(student_extract, "_invoke_structured", fake_questionnaire)
    result = test_client.put("/api/v1/questionnaire", json={
        "rawAnswers": "I want a PhD. My question: How can retrieval improve? Study synthetic records.",
        "factIds": ["fact-1"], "explore": False, "deepseek_consent": True,
    })

    assert result.status_code == 200
    assert result.json()["questions"][0]["id"] == "question-1"
    assert result.json()["ready_for_matching"] is True
    assert "How can retrieval improve?" in captured["answers"]
    document = store.read(test_client.cookies.get(SESSION_COOKIE_NAME))
    assert document.questionnaire.research_questions[0].id == "question-1"


def test_model_cannot_drop_or_reorder_questions(monkeypatch, client):
    test_client, store = client
    monkeypatch.setattr(student_extract, "_invoke_structured", _fake_resume_extraction)
    assert _upload(test_client).status_code == 200
    assert test_client.patch("/api/v1/profile", json={"facts": [{
        "id": "fact-1", "text": "Synthetic project", "confirmed": True,
    }]}).status_code == 200
    session_id = test_client.cookies.get(SESSION_COOKIE_NAME)
    body = {
        "questions": [
            {"id": "q1", "text": "First question?", "detail": "First explanation."},
            {"id": "q2", "text": "Second question?", "detail": "Second explanation."},
        ],
        "factIds": ["fact-1"], "goal": "PhD", "explore": False,
        "deepseek_consent": True,
    }
    monkeypatch.setattr(student_extract, "_invoke_structured", lambda *_args: QuestionnaireFields(
        research_questions=[{"id": "q1", "question": "First question?", "explanation": "First explanation."}],
        contact_purpose="PhD",
    ))
    dropped = test_client.put("/api/v1/questionnaire", json=body)
    assert dropped.status_code == 422
    assert dropped.json()["detail"]["code"] == "question_set_changed"
    assert store.read(session_id).questionnaire.research_questions == []

    monkeypatch.setattr(student_extract, "_invoke_structured", lambda *_args: QuestionnaireFields(
        research_questions=[
            {"id": "q2", "question": "Second question?", "explanation": "Second explanation."},
            {"id": "q1", "question": "First question?", "explanation": "First explanation."},
        ],
        contact_purpose="PhD",
    ))
    reordered = test_client.put("/api/v1/questionnaire", json=body)
    assert reordered.status_code == 200
    assert [q["id"] for q in reordered.json()["questions"]] == ["q1", "q2"]


def test_clear_removes_session_and_old_cookie_cannot_read_it(monkeypatch, client):
    test_client, store = client
    monkeypatch.setattr(student_extract, "_invoke_structured", _fake_resume_extraction)
    assert _upload(test_client).status_code == 200
    old_session_id = test_client.cookies.get(SESSION_COOKIE_NAME)

    cleared = test_client.delete("/api/v1/account/data")

    assert cleared.status_code == 204
    assert test_client.cookies.get(SESSION_COOKIE_NAME) is None
    with pytest.raises(SessionNotFound):
        store.read(old_session_id)
    test_client.cookies.set(SESSION_COOKIE_NAME, old_session_id)
    expired = test_client.patch("/api/v1/profile", json={"facts": []})
    assert expired.status_code == 410
    assert expired.json()["detail"]["code"] == "session_expired"


def test_in_memory_reader_supports_txt_and_docx_bytes():
    txt = read_resume_bytes("synthetic.txt", b"Project: Synthetic retrieval")
    assert txt[0].text == "Project: Synthetic retrieval"
    assert txt[0].paragraph == 1

    doc = Document()
    doc.add_paragraph("Synthetic research project")
    buffer = BytesIO()
    doc.save(buffer)
    docx = read_resume_bytes("synthetic.docx", buffer.getvalue())
    assert docx[0].text == "Synthetic research project"
    assert docx[0].paragraph == 1


def test_session_store_expires_idle_documents():
    now = [100.0]
    store = StudentSessionStore(ttl_seconds=5, clock=lambda: now[0])
    document = _fake_document()
    session_id = store.create(document)

    now[0] = 104.0
    assert store.read(session_id).resume_review_completed is False
    now[0] = 110.0
    assert store.expire() == 1
    with pytest.raises(SessionNotFound):
        store.read(session_id)


def test_stale_questionnaire_result_cannot_overwrite_session():
    store = StudentSessionStore()
    session_id = store.create(_fake_document())
    snapshot, revision = store.snapshot(session_id)
    store.update(session_id, lambda document: document)

    with pytest.raises(SessionConflict):
        store.replace(session_id, revision, snapshot)


def _fake_document():
    from apps.api.app.student_schemas import QuestionnaireInput, StudentDocument

    return StudentDocument(resume=ResumeExtraction(), questionnaire=QuestionnaireInput())
