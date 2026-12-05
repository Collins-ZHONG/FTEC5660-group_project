"""A's offline vertical slice: TXT -> in-memory matching -> evidence checks.

No network access or output files. Run: python -m app.demo (from apps/api).
"""

from __future__ import annotations

import pathlib
import re

from . import faculty_extract as fe
from . import matching
from . import source_reader as sr
from .schemas import (
    MatchRequest,
    MatchResponse,
    ProfessorRecord,
    QuestionnaireResponse,
    ResearchQuestion,
    ResumeFact,
    StudentProfile,
)

DATA_DIR = pathlib.Path(__file__).resolve().parents[3] / "data" / "profs_original"
LINK_RE = re.compile(r"\[([^\]\[]+)\]\([^)\s]+\)")


def normalize_span(s: str) -> str:
    s = LINK_RE.sub(lambda m: m.group(1), s)
    s = s.replace("_", "")
    return " ".join(s.split())


def verify_offsets(records: list[ProfessorRecord], data_dir: pathlib.Path) -> tuple[int, int]:
    """Every research chunk must locate at [char_start, char_end) in its source txt."""
    ok = bad = 0
    for rec in records:
        for chunk in rec.research_chunks:
            if not chunk.source_file:
                bad += 1
                continue
            # Read bytes, not text: read_text() turns \r\n into \n and shifts every offset.
            text = (data_dir / chunk.source_file).read_bytes().decode("utf-8", "replace")
            if normalize_span(text[chunk.char_start:chunk.char_end]) == normalize_span(chunk.quote):
                ok += 1
            else:
                bad += 1
    return ok, bad


def synthetic_student() -> tuple[StudentProfile, QuestionnaireResponse]:
    """Synthetic student data: contains no real personal information."""
    student = StudentProfile(
        student_id="stu_synthetic_001",
        confirmed_facts=[
            ResumeFact(fact_id="exp_001",
                       text="Used DQN to allocate portfolio weights; backtest Sharpe improved by 0.3",
                       confirmed=True),
            ResumeFact(fact_id="exp_002",
                       text="Used a graph neural network to detect transaction cycles; recall 0.81",
                       confirmed=True),
            ResumeFact(fact_id="exp_003",
                       text="Built a sentiment factor from annual report text, not yet validated",
                       confirmed=False),
        ],
    )
    questionnaire = QuestionnaireResponse(
        research_questions=[
            ResearchQuestion(question_id="q1",
                             text="reinforcement learning for asset allocation and algorithmic trading",
                             priority=1),
            ResearchQuestion(question_id="q2",
                             text="graph mining for financial risk control", priority=2),
            ResearchQuestion(question_id="q3",
                             text="natural language processing for financial text analysis", priority=3),
        ],
        purpose="phd",
        method_preferences=["reinforcement learning", "graph"],
    )
    return student, questionnaire


def verify_scores(responses: list[MatchResponse]) -> tuple[int, int]:
    """E and I must be recomputable from the returned evidence edges, and S must be 0.7E+0.3I."""
    ok = bad = 0
    for resp in responses:
        for r in resp.results:
            exp = [e for e in r.evidence if e.student_input_type == "experience"]
            q = [e for e in r.evidence if e.student_input_type == "research_question"]
            good = True
            if resp.mode == "explore":
                good = r.E is None and r.S == r.I and not exp
            elif exp and q:
                good = (abs(r.E - max(e.similarity_r for e in exp)) < 1e-6
                        and abs(r.I - max(e.similarity_r for e in q)) < 1e-6
                        and abs(r.S - (0.7 * r.E + 0.3 * r.I)) < 1e-3)
            ok, bad = (ok + 1, bad) if good else (ok, bad + 1)
    return ok, bad


def run() -> int:
    profiles, statements = sr.read_all(DATA_DIR)
    records, report = fe.extract_all(profiles, statements)
    ok, bad = verify_offsets(records, DATA_DIR)

    student, questionnaire = synthetic_student()
    ctx = matching.MatchContext(student=student, questionnaire=questionnaire, professors=records)

    cases: list[tuple[str, MatchRequest]] = [
        ("scenario1_one_experience",
         MatchRequest(research_question_id="q1", selected_experience_ids=["exp_001"], mode="normal")),
        ("scenario2_two_experiences_q1",
         MatchRequest(research_question_id="q1", selected_experience_ids=["exp_001", "exp_002"],
                      mode="normal")),
        ("scenario2_two_experiences_q2",
         MatchRequest(research_question_id="q2", selected_experience_ids=["exp_001", "exp_002"],
                      mode="normal")),
        ("scenario2_two_experiences_q3",
         MatchRequest(research_question_id="q3", selected_experience_ids=["exp_001", "exp_002"],
                      mode="normal")),
        ("scenario3_explore_no_experience",
         MatchRequest(research_question_id="q1", selected_experience_ids=[], mode="explore")),
    ]

    responses: list[MatchResponse] = []
    print(f"Read {len(profiles)} supervisor files, skipped {len(statements)} statement files")
    print(f"{report.chunks_total} research chunks; offset check {ok} passed / {bad} failed")
    print(f"recruitment {report.recruitment}\n")

    for name, req in cases:
        resp: MatchResponse = matching.match(req, ctx)
        responses.append(resp)
        print(f"{name}  mode={resp.mode}")
        print(f"   {len(resp.results)} candidates; {sum(len(r.evidence) for r in resp.results)} evidence edges")

    score_ok, score_bad = verify_scores(responses)
    print(f"score recomputation {score_ok} passed / {score_bad} failed")
    return 0 if bad == 0 and score_bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(run())
