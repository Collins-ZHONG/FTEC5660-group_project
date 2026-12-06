"""A05/A06/A07: transient vectors, double-max ranking, evidence edges.

Scoring contract (development_guide.md section 3):
    r(a,b) = (1 + cos(a,b)) / 2
    E(p)   = max_e max_c r(e,c)       e comes only from the confirmed experiences the student selected
    I(p)   = max_c r(q,c)
    S(p)   = 0.7E + 0.3I
Ties are broken by normalized official URL, then by name; the number of matched chunks does not take
part. Explore mode (changing direction / no selected experience) ranks by I only, and E is null - it must
never be written as 0.

Supervisor objects, vectors and results exist only inside this call: no database, no cache, no log.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import topic_lexicon as provider
from .schemas import (
    EvidenceEdge,
    MatchRequest,
    MatchResponse,
    ProfessorRecord,
    QuestionnaireResponse,
    RecruitmentState,
    RightsStatus,
    ReviewStatus,
    StudentProfile,
    SupervisorBrief,
    SupervisorResult,
)

ALGORITHM_VERSION = "0.1.0"
WEIGHT_E = 0.7
WEIGHT_I = 0.3
MAX_EDGES_PER_INPUT = 3


class MatchError(Exception):
    """A deterministic failure carrying an error code the API layer maps to a status code."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass
class MatchContext:
    student: StudentProfile
    questionnaire: QuestionnaireResponse
    professors: list[ProfessorRecord]
    provider_version: str = provider.PROVIDER_VERSION


def r_of(cos: float) -> float:
    return round((1.0 + cos) / 2.0, 4)


def _question(ctx: MatchContext, question_id: str):
    for q in ctx.questionnaire.research_questions:
        if q.question_id == question_id:
            return q
    raise MatchError("research_question_not_found", question_id)


def _selected_facts(ctx: MatchContext, ids: list[str]):
    confirmed = {f.fact_id: f for f in ctx.student.confirmed_facts if f.confirmed}
    picked = []
    for fid in ids:
        fact = confirmed.get(fid)
        if fact is None:
            all_ids = {f.fact_id for f in ctx.student.confirmed_facts}
            raise MatchError("unconfirmed_fact" if fid in all_ids else "invalid_experience_id", fid)
        picked.append(fact)
    return picked


def _passes_filters(prof: ProfessorRecord, req: MatchRequest) -> bool:
    if req.only_confirmed_open and prof.recruitment.state is not RecruitmentState.confirmed_open:
        return False
    if req.exclude_topics:
        blob = " ".join(c.quote for c in prof.research_chunks).lower()
        if any(t.lower() in blob for t in req.exclude_topics):
            return False
    return True


def _gaps(prof: ProfessorRecord, q_vec: list[float]) -> list[str]:
    """Topics the research question touches that this profile does not cover at all. Advisory only."""
    topic_names = list(provider.TOPIC_LEXICON)
    chunk_vecs = [provider.embed(c.quote) for c in prof.research_chunks]
    gaps: list[str] = []
    for dim, name in enumerate(topic_names):
        if q_vec[dim] > 0 and not any(v[dim] > 0 for v in chunk_vecs):
            gaps.append(f"No coverage of topic: {name}")
    return gaps[:3]


def match(request: MatchRequest, ctx: MatchContext) -> MatchResponse:
    question = _question(ctx, request.research_question_id)
    facts = _selected_facts(ctx, request.selected_experience_ids)

    mode = request.mode
    if mode == "normal" and not facts:
        mode = "explore"          # changing direction / no selected experience: rank by I only, no fake E

    q_vec = provider.embed(question.text)
    fact_vecs = [(f.fact_id, provider.embed(f.text)) for f in facts]

    results: list[SupervisorResult] = []
    for prof in ctx.professors:
        if prof.review_status is not ReviewStatus.approved:
            continue                              # unreviewed profiles never enter public results
        if prof.rights_status is not RightsStatus.quote_ok:
            continue
        if not prof.research_chunks:
            continue
        if not _passes_filters(prof, request):
            continue

        chunk_vecs = [(c, provider.embed(c.quote)) for c in prof.research_chunks]
        q_edges: list[EvidenceEdge] = []
        exp_edges: list[EvidenceEdge] = []

        for chunk, cvec in chunk_vecs:
            if not request.experience_only:
                rq = r_of(provider.cosine(q_vec, cvec))
                q_edges.append(_edge("research_question", question.question_id, chunk, prof, rq))
            for fid, fvec in fact_vecs:
                re_ = r_of(provider.cosine(fvec, cvec))
                exp_edges.append(_edge("experience", fid, chunk, prof, re_))

        q_edges.sort(key=lambda e: -e.similarity_r)
        exp_edges.sort(key=lambda e: -e.similarity_r)

        i_val = q_edges[0].similarity_r if q_edges else None
        e_val = exp_edges[0].similarity_r if (mode == "normal" and exp_edges) else None

        if mode == "explore":
            s_val = i_val
        elif e_val is not None and i_val is not None:
            s_val = round(WEIGHT_E * e_val + WEIGHT_I * i_val, 4)
        else:
            s_val = e_val if request.experience_only else i_val

        top_edges = q_edges[:MAX_EDGES_PER_INPUT] + (
            exp_edges[:MAX_EDGES_PER_INPUT] if mode == "normal" else [])

        insufficient = not any(e.similarity_r > 0.5 for e in top_edges)
        results.append(SupervisorResult(
            rank=0,
            supervisor=SupervisorBrief(
                supervisor_id=prof.supervisor_id,
                display_name=prof.display_name,
                institution=prof.institution,
                department=prof.department,
                profile_url=prof.profile_url,
                normalized_profile_url=prof.normalized_profile_url,
                extraction_depth=prof.extraction_depth,
                sparse=prof.sparse,
                position=prof.position,
                education=prof.education,
                career_excerpt=prof.career_excerpt,
                personal_url=prof.personal_url,
                research_areas=[chunk.quote for chunk in prof.research_chunks[:4]],
            ),
            E=e_val,
            I=i_val,
            S=round(s_val, 4) if s_val is not None else None,
            evidence_status="insufficient_evidence" if insufficient else "ok",
            recruitment=prof.recruitment,
            evidence=top_edges,
            gaps=_gaps(prof, q_vec) if mode == "normal" and not request.experience_only else [],
        ))

    results.sort(key=lambda r: (
        -(r.S if r.S is not None else -1.0),
        r.supervisor.normalized_profile_url,
        r.supervisor.display_name,
    ))
    for n, r in enumerate(results, 1):
        r.rank = n

    return MatchResponse(
        algorithm_version=f"{ALGORITHM_VERSION}+{ctx.provider_version}",
        research_question_id=request.research_question_id,
        mode=mode,
        results=results[: max(1, request.limit)],
    )


def _edge(kind: str, input_id: str, chunk, prof: ProfessorRecord, r: float) -> EvidenceEdge:
    return EvidenceEdge(
        student_input_type=kind,
        student_input_id=input_id,
        chunk_id=chunk.chunk_id,
        quote=chunk.quote,
        char_start=chunk.char_start,
        char_end=chunk.char_end,
        source_url=chunk.source_url or prof.profile_url,
        source_version=chunk.source_version,
        similarity_r=r,
    )
