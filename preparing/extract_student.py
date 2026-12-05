"""Local extraction preview. Output stays in memory/stdout unless the user redirects it."""

import argparse
from pathlib import Path

from apps.api.app.services.resume_reader import read_resume
from apps.api.app.services.student_extract import extract_student_document


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Use DeepSeek to turn a CV and free-text questionnaire answers into transient JSON"
    )
    parser.add_argument("--cv", type=Path, required=True)
    parser.add_argument(
        "--questionnaire",
        type=Path,
        required=True,
        help="Plain-text file containing the student's questionnaire answers",
    )
    parser.add_argument(
        "--deepseek-consent",
        action="store_true",
        help="Authorize sending best-effort deidentified CV and answer text to DeepSeek",
    )
    args = parser.parse_args()
    raw_answers = args.questionnaire.read_text(encoding="utf-8")
    document = extract_student_document(
        read_resume(args.cv),
        raw_answers,
        deepseek_consent=args.deepseek_consent,
    )
    print(document.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
