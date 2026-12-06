"""Data contract: ProfessorRecord / MatchResult and the objects around them.

Fields follow development_guide.md section 3; the meaning of the scoring fields E / I / S is documented
in matching.py. Supervisor objects exist only inside a request, and no field may be written to a
database, a cache or a log.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class ExtractionDepth(str, Enum):
    """How the source was captured: full_page = whole page copy, fact_extract = factual excerpt."""

    full_page = "full_page"
    fact_extract = "fact_extract"


class RightsStatus(str, Enum):
    quote_ok = "quote_ok"            # a minimal, necessary short quote may be shown
    metadata_only = "metadata_only"  # only the link and a team-written summary
    unknown = "unknown"              # unverified, never enters public results


class RecruitmentState(str, Enum):
    confirmed_open = "confirmed_open"
    confirmed_closed = "confirmed_closed"
    unknown = "unknown"


class ReviewStatus(str, Enum):
    approved = "approved"
    needs_review = "needs_review"


class ResearchChunk(BaseModel):
    """One research chunk. char_start/char_end point into the original source txt."""

    chunk_id: str
    quote: str
    char_start: int
    char_end: int
    truncated: bool = False
    source_url: str | None = None
    source_file: str | None = Field(None, description="Source txt filename, for offline offset checks")
    source_version: str = ""


class RecruitmentStatus(BaseModel):
    state: RecruitmentState = RecruitmentState.unknown
    checked_at: str
    source_url: str | None = None
    quote: str | None = None


class ProfessorRecord(BaseModel):
    supervisor_id: str
    display_name: str
    institution: str
    department: str
    profile_url: str | None
    normalized_profile_url: str
    research_chunks: list[ResearchChunk]
    position: str = ""
    education: str = ""
    career_excerpt: str = ""
    personal_url: str | None = None
    extraction_depth: ExtractionDepth
    rights_status: RightsStatus
    recruitment: RecruitmentStatus
    review_status: ReviewStatus
    sparse: bool = False
    source_version: str = ""


class SupervisorBrief(BaseModel):
    """Summary of a supervisor for the results page, so the full record is not sent to the client."""

    supervisor_id: str
    display_name: str
    institution: str
    department: str
    profile_url: str | None
    normalized_profile_url: str
    extraction_depth: ExtractionDepth
    sparse: bool
    position: str = ""
    education: str = ""
    career_excerpt: str = ""
    personal_url: str | None = None
    research_areas: list[str] = Field(default_factory=list)


class EvidenceEdge(BaseModel):
    """Evidence edge: connects exactly one kind of student input to one supervisor research chunk."""

    student_input_type: Literal["experience", "research_question"]
    student_input_id: str
    chunk_id: str
    quote: str
    char_start: int
    char_end: int
    source_url: str | None
    source_version: str
    similarity_r: float


class SupervisorResult(BaseModel):
    rank: int
    supervisor: SupervisorBrief
    E: float | None = Field(None, description="Experience score; null in explore mode, never 0")
    I: float | None = Field(None, description="Intent score")
    S: float | None = Field(None, description="Ranking value only; it is not a probability")
    evidence_status: Literal["ok", "insufficient_evidence"]
    recruitment: RecruitmentStatus
    evidence: list[EvidenceEdge] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)


class MatchResponse(BaseModel):
    algorithm_version: str
    research_question_id: str
    mode: Literal["normal", "explore"]
    tie_break: str = "normalized_profile_url_then_name"
    results: list[SupervisorResult]


class MatchRequest(BaseModel):
    """A's internal matching request, built from the current student session.

    The HTTP route accepts only a question ID; the other choices come from reviewed session data.
    """

    research_question_id: str = "q1"
    selected_experience_ids: list[str] = Field(default_factory=list, max_length=200)
    experience_only: bool = False
    mode: Literal["normal", "explore"] = "normal"
    exclude_topics: list[str] = Field(default_factory=list)
    only_confirmed_open: bool = False
    limit: int = 10


class ResumeFact(BaseModel):
    """A confirmed CV fact (B's contract, A only consumes it). Unconfirmed facts never enter matching."""

    fact_id: str
    text: str
    confirmed: bool = False


class ResearchQuestion(BaseModel):
    question_id: str
    text: str
    priority: int = 1


class QuestionnaireResponse(BaseModel):
    """B's contract, A only consumes it. Research questions are ordered by priority, 1 to 3 of them."""

    research_questions: list[ResearchQuestion] = Field(min_length=1, max_length=3)
    purpose: Literal["phd", "mphil", "ra"] = "phd"
    method_preferences: list[str] = Field(default_factory=list)
    exclude_topics: list[str] = Field(default_factory=list)


class StudentProfile(BaseModel):
    """B's contract, A only consumes it. Contains confirmed ResumeFacts only."""

    student_id: str
    confirmed_facts: list[ResumeFact] = Field(default_factory=list)
