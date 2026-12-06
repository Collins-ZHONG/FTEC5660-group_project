"""Synthetic HTTP flow from reviewed student input through A's real matching service."""

import json

import pytest
from fastapi.testclient import TestClient

from apps.api.app import demo, matching
from apps.api.app.api.v1.students import SESSION_COOKIE_NAME
from apps.api.app.main import app
from apps.api.app.services import student_extract
from apps.api.app.services.session_store import StudentSessionStore
from apps.api.app.student_schemas import (
    ExtractedFact,
    QuestionnaireFields,
    ResumeExtraction,
)

CV_TEXT = "Project: Built a synthetic graph database retrieval prototype."
QUESTIONS = [
    {"id": "q1", "text": "How can graph retrieval improve?", "detail": "Study synthetic records."},
    {"id": "q2", "text": "How can database queries scale?", "detail": "Study query throughput."},
]


@pytest.fixture
def client(monkeypatch):
    old_store = app.state.student_session_store
    store = StudentSessionStore(ttl_seconds=120)
    app.state.student_session_store = store

    def fake_invoke(_prompt, schema, values):
        if schema is ResumeExtraction:
            return ResumeExtraction(facts=[ExtractedFact(
                id="model-id-ignored",
                kind="experience",
                label="Synthetic graph retrieval",
                source={"quote": "Built a synthetic graph database retrieval prototype", "paragraph": 1},
                confidence="high",
            )])
        answers = json.loads(values["answers"])
        return QuestionnaireFields.model_validate({
            "research_questions": [
                {"id": question["id"], "question": question["text"], "explanation": question["detail"]}
                for question in answers["ordered_questions"]
            ],
            "contact_purpose": answers["contact_purpose"],
        })

    monkeypatch.setattr(student_extract, "_invoke_structured", fake_invoke)
    with TestClient(app) as test_client:
        yield test_client, store
    store.clear()
    app.state.student_session_store = old_store


def _upload_and_review(test_client: TestClient) -> str:
    uploaded = test_client.post("/api/v1/resumes", data={"deepseek_consent": "true"}, files={
        "file": ("synthetic.txt", CV_TEXT.encode("utf-8"), "text/plain"),
    })
    assert uploaded.status_code == 200
    assert uploaded.json()["facts"][0]["id"] == "fact-1"
    reviewed = test_client.patch("/api/v1/profile", json={"facts": [{
        "id": "fact-1",
        "text": "I built a synthetic graph database retrieval prototype.",
        "confirmed": True,
    }]})
    assert reviewed.status_code == 200
    return test_client.cookies.get(SESSION_COOKIE_NAME)


def test_live_page_is_served_with_same_origin_api_config(client):
    test_client, _store = client
    page = test_client.get("/app/")
    config = test_client.get("/app/config.js")

    assert page.status_code == config.status_code == 200
    assert 'src="gateway.js"' in page.text
    assert 'src="studio.js"' in page.text
    assert 'location.pathname.startsWith("/app/")' in config.text
    assert '"/api/v1"' in config.text


def _save_questionnaire(test_client: TestClient, *, explore: bool = False, exclusions: str = "") -> None:
    response = test_client.put("/api/v1/questionnaire", json={
        "questions": QUESTIONS,
        "factIds": [] if explore else ["fact-1"],
        "goal": "PhD",
        "explore": explore,
        "methods": "graph",
        "exclusions": exclusions,
        "deepseek_consent": True,
    })
    assert response.status_code == 200
    assert response.json()["ready_for_matching"] is True


def test_http_normal_matching_uses_session_and_real_a_service(monkeypatch, client):
    test_client, _store = client
    session_id = _upload_and_review(test_client)
    _save_questionnaire(test_client, exclusions="unlikely_exclusion_marker")

    def synthetic_student_must_not_run():
        pytest.fail("HTTP matching must not read the offline synthetic student")

    monkeypatch.setattr(demo, "synthetic_student", synthetic_student_must_not_run)
    real_match = matching.match
    seen = []

    def capture_match(match_request, context):
        seen.append((match_request, context.student, context.questionnaire))
        return real_match(match_request, context)

    monkeypatch.setattr(matching, "match", capture_match)
    first = test_client.post("/api/v1/matches", json={"questionId": "q1"})
    second = test_client.post("/api/v1/matches", json={"questionId": "q2"})

    assert first.status_code == second.status_code == 200
    assert first.json()["research_question_id"] == "q1"
    assert second.json()["research_question_id"] == "q2"
    assert all(response.json()["mode"] == "normal" for response in (first, second))
    assert all(response.json()["results"] for response in (first, second))
    for response in (first, second):
        for result in response.json()["results"]:
            assert result["E"] is not None and result["I"] is not None
            assert result["S"] == pytest.approx(round(0.7 * result["E"] + 0.3 * result["I"], 4))
            assert result["evidence"]
            assert all(edge["source_version"] for edge in result["evidence"])
    assert [request.research_question_id for request, _student, _questions in seen] == ["q1", "q2"]
    assert all(request.selected_experience_ids == ["fact-1"] for request, _, _ in seen)
    assert all(request.exclude_topics == ["unlikely_exclusion_marker"] for request, _, _ in seen)
    assert all(student.student_id == session_id for _, student, _ in seen)
    assert all([fact.fact_id for fact in student.confirmed_facts] == ["fact-1"] for _, student, _ in seen)


def test_http_exploration_matching_has_no_experience_score(client):
    test_client, _store = client
    _upload_and_review(test_client)
    _save_questionnaire(test_client, explore=True)

    response = test_client.post("/api/v1/matches", json={"questionId": "q1"})

    assert response.status_code == 200
    assert response.json()["mode"] == "explore"
    assert response.json()["results"]
    for result in response.json()["results"]:
        assert result["E"] is None
        assert result["S"] == result["I"]
        assert all(edge["student_input_type"] == "research_question" for edge in result["evidence"])


def test_matches_requires_session_review_and_owned_question(client):
    test_client, _store = client
    absent = test_client.post("/api/v1/matches", json={"questionId": "q1"})
    assert absent.status_code == 401
    assert absent.json()["detail"]["code"] == "session_required"

    _upload_and_review(test_client)
    incomplete = test_client.post("/api/v1/matches", json={"questionId": "q1"})
    assert incomplete.status_code == 409
    assert incomplete.json()["detail"]["code"] == "questionnaire_incomplete"

    _save_questionnaire(test_client)
    unknown = test_client.post("/api/v1/matches", json={"questionId": "not-in-this-session"})
    assert unknown.status_code == 404
    assert unknown.json()["detail"]["code"] == "research_question_not_found"
    forged = test_client.post("/api/v1/matches", json={
        "questionId": "q1", "mode": "explore", "selected_experience_ids": [],
    })
    assert forged.status_code == 422


def test_unreviewed_resume_cannot_match(client):
    test_client, _store = client
    uploaded = test_client.post("/api/v1/resumes", data={"deepseek_consent": "true"}, files={
        "file": ("synthetic.txt", CV_TEXT.encode("utf-8"), "text/plain"),
    })
    assert uploaded.status_code == 200

    response = test_client.post("/api/v1/matches", json={"questionId": "q1"})

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "resume_review_required"


def test_cleared_or_expired_session_cannot_match(client):
    test_client, store = client
    session_id = _upload_and_review(test_client)
    _save_questionnaire(test_client)
    assert test_client.delete("/api/v1/account/data").status_code == 204
    test_client.cookies.set(SESSION_COOKIE_NAME, session_id)
    cleared = test_client.post("/api/v1/matches", json={"questionId": "q1"})
    assert cleared.status_code == 410
    assert cleared.json()["detail"]["code"] == "session_expired"

    test_client.cookies.clear()
    new_session_id = _upload_and_review(test_client)
    _save_questionnaire(test_client)
    store.delete(new_session_id)
    expired = test_client.post("/api/v1/matches", json={"questionId": "q1"})
    assert expired.status_code == 410


@pytest.mark.parametrize("change,code,status", [
    ("update", "session_changed", 409),
    ("delete", "session_expired", 410),
])
def test_match_result_rejected_when_session_changes_during_scoring(monkeypatch, client, change, code, status):
    test_client, store = client
    session_id = _upload_and_review(test_client)
    _save_questionnaire(test_client)
    real_match = matching.match

    def change_session_then_match(match_request, context):
        result = real_match(match_request, context)
        if change == "update":
            store.update(session_id, lambda document: document)
        else:
            store.delete(session_id)
        return result

    monkeypatch.setattr(matching, "match", change_session_then_match)
    response = test_client.post("/api/v1/matches", json={"questionId": "q1"})

    assert response.status_code == status
    assert response.json()["detail"]["code"] == code


def test_experience_only_matches_three_confirmed_facts_without_model(monkeypatch, client):
    test_client, store = client
    session_id = _upload_and_review(test_client)
    fact_ids = ["fact-1", "fact-2", "fact-3"]

    def add_experiences(document):
        fact = document.resume.facts[0]
        resume = document.resume.model_copy(update={
            "facts": [fact.model_copy(update={"id": fact_id}) for fact_id in fact_ids],
        })
        return document.model_copy(update={"resume": resume})

    store.update(session_id, add_experiences)

    def unexpected_model(*args, **kwargs):
        pytest.fail("Experience-only matching must not call the questionnaire model")

    monkeypatch.setattr(student_extract, "_invoke_structured", unexpected_model)
    saved = test_client.put("/api/v1/questionnaire", json={
        "goal": "PhD", "factIds": fact_ids, "experienceOnly": True,
    })
    assert saved.status_code == 200
    assert saved.json()["factIds"] == fact_ids
    response = test_client.post("/api/v1/matches", json={"questionId": "experience-only"})
    assert response.status_code == 200
    rows = response.json()["results"]
    assert rows
    assert all(row["I"] is None and row["E"] == row["S"] for row in rows)
    assert all(edge["student_input_type"] == "experience" for row in rows for edge in row["evidence"])
