"""Manual DeepSeek smoke test using fixed synthetic student text only.

Run explicitly with --deepseek-consent. This script is not collected by pytest and
prints no student text or model JSON.
"""

from __future__ import annotations

import argparse
import json
import os

from dotenv import load_dotenv

from apps.api.app.services.resume_reader import blocks_from_text
from apps.api.app.services.student_extract import extract_questionnaire, extract_resume

CV_TEXT = "Built a synthetic graph database retrieval prototype"
QUESTIONS = [
    {
        "id": "q1",
        "text": "How can graph retrieval improve?",
        "detail": "Test on synthetic records.",
    },
    {
        "id": "q2",
        "text": "How can database queries scale?",
        "detail": "Evaluate synthetic workloads.",
    },
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deepseek-consent", action="store_true")
    args = parser.parse_args()
    if not args.deepseek_consent:
        parser.error("Explicit consent is required for external DeepSeek processing")

    load_dotenv()
    if not os.getenv("DEEPSEEK_API_KEY"):
        parser.error("DEEPSEEK_API_KEY is not configured")
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"

    resume = extract_resume(blocks_from_text(CV_TEXT), deepseek_consent=True)
    answers = json.dumps({
        "ordered_questions": QUESTIONS,
        "contact_purpose": "PhD",
        "method_or_data_preferences": "",
        "exclusions": "",
    })
    questionnaire = extract_questionnaire(
        answers,
        deepseek_consent=True,
        expected_question_ids=[question["id"] for question in QUESTIONS],
    )

    verified = all(fact.source.quote in CV_TEXT for fact in resume.facts)
    ids = [question.id for question in questionnaire.research_questions]
    complete = questionnaire.questionnaire_complete
    print(
        "DeepSeek synthetic smoke: "
        f"verified_facts={len(resume.facts)}, grounded={verified}, "
        f"question_count={len(ids)}, ordered_ids_ok={ids == ['q1', 'q2']}, "
        f"questionnaire_complete={complete}"
    )
    return 0 if verified and ids == ["q1", "q2"] and complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
