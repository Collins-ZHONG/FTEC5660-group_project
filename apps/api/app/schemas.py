"""数据契约：ProfessorRecord / MatchResult 及周边对象。

字段依据 development_guide.md 第 3 节；排序字段 E / I / S 的含义见 matching.py。
导师对象只在请求内存在，任何字段都不得写库、写缓存或进日志。
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class ExtractionDepth(str, Enum):
    """采集深度。full_page=整页复制；fact_extract=事实摘录。"""

    full_page = "full_page"
    fact_extract = "fact_extract"


class RightsStatus(str, Enum):
    quote_ok = "quote_ok"            # 可使用最小必要短引文
    metadata_only = "metadata_only"  # 只展示链接与团队自写摘要
    unknown = "unknown"              # 未核实，不进入公开结果


class RecruitmentState(str, Enum):
    confirmed_open = "confirmed_open"
    confirmed_closed = "confirmed_closed"
    unknown = "unknown"


class ReviewStatus(str, Enum):
    approved = "approved"
    needs_review = "needs_review"


class ResearchChunk(BaseModel):
    """一条研究块。char_start/char_end 指向来源 txt 的原始偏移。"""

    chunk_id: str
    quote: str
    char_start: int
    char_end: int
    truncated: bool = False
    source_url: str | None = None
    source_file: str | None = Field(None, description="来源 txt 文件名，供离线核对偏移")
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
    extraction_depth: ExtractionDepth
    rights_status: RightsStatus
    recruitment: RecruitmentStatus
    review_status: ReviewStatus
    sparse: bool = False
    source_version: str = ""


class SupervisorBrief(BaseModel):
    """结果页展示用的导师摘要，避免把整份记录发给前端。"""

    supervisor_id: str
    display_name: str
    institution: str
    department: str
    profile_url: str | None
    normalized_profile_url: str
    extraction_depth: ExtractionDepth
    sparse: bool


class EvidenceEdge(BaseModel):
    """证据边：只连接一种学生输入与一条导师研究块。"""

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
    E: float | None = Field(None, description="经历分；探索模式为 null，不得写成 0")
    I: float | None = Field(None, description="意向分")
    S: float | None = Field(None, description="仅用于排序，不是概率")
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
    """POST /api/v1/matches 的请求体。

    CV/profile 与问卷从已认证账户读取，这里只收用户本次的选择。
    """

    research_question_id: str = "q1"
    selected_experience_ids: list[str] = Field(default_factory=list, max_length=2)
    mode: Literal["normal", "explore"] = "normal"
    exclude_topics: list[str] = Field(default_factory=list)
    only_confirmed_open: bool = False
    limit: int = 10


class ResumeFact(BaseModel):
    """已确认的 CV 事实（B 的契约，A 只消费）。未确认的不进入匹配。"""

    fact_id: str
    text: str
    confirmed: bool = False


class ResearchQuestion(BaseModel):
    question_id: str
    text: str
    priority: int = 1


class QuestionnaireResponse(BaseModel):
    """B 的契约，A 只消费。研究问题按优先级排序，1–3 个。"""

    research_questions: list[ResearchQuestion] = Field(min_length=1, max_length=3)
    purpose: Literal["phd", "mphil", "ra"] = "phd"
    method_preferences: list[str] = Field(default_factory=list)
    exclude_topics: list[str] = Field(default_factory=list)


class StudentProfile(BaseModel):
    """B 的契约，A 只消费。只包含已确认的 ResumeFact。"""

    student_id: str
    confirmed_facts: list[ResumeFact] = Field(default_factory=list)
