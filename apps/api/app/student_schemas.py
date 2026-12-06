"""Student-side extraction contract; no faculty or match data is persisted here."""

"""Student-side extraction contract; no faculty or match data is persisted here."""

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FactKind(str, Enum):
    MAJOR = "major"
    COURSE = "course"
    SKILL = "skill"
    EXPERIENCE = "experience"
    STATED_RESEARCH_INTEREST = "stated_research_interest"


class SourceLocation(StrictModel):
    quote: str = Field(min_length=1)
    page: int | None = Field(default=None, ge=1)
    paragraph: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def require_location(self):
        if self.page is None and self.paragraph is None:
            raise ValueError("A source location needs a page or paragraph")
        return self


class ExtractedFact(StrictModel):
    id: str = ""
    kind: FactKind
    label: str = Field(min_length=1)
    details: str | None = None
    task: str | None = None
    method: str | None = None
    result: str | None = None
    source: SourceLocation
    confidence: Literal["high", "medium", "low"]
    confirmed: bool = False
    confirmed_text: str | None = None


class ResumeExtraction(StrictModel):
    facts: list[ExtractedFact] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ResearchQuestion(StrictModel):
    id: str = ""
    question: str = Field(min_length=1)
    explanation: str | None = None


class QuestionnaireFields(StrictModel):
    """Fields normalized by AI from the student's free-text answers."""

    research_questions: list[ResearchQuestion] = Field(default_factory=list, max_length=3)
    contact_purpose: Literal["PhD", "MPhil", "RA"] | None = None
    method_or_data_preferences: str | None = None
    exclusions: str | None = None
    warnings: list[str] = Field(default_factory=list)


class QuestionnaireInput(QuestionnaireFields):
    """Normalized questionnaire plus deterministic completeness information."""

    @computed_field
    @property
    def missing_required_fields(self) -> list[str]:
        missing: list[str] = []
        if not self.research_questions:
            missing.append("research_questions")
        for index, question in enumerate(self.research_questions, start=1):
            if not question.explanation:
                missing.append(f"research_questions[{index}].explanation")
        if self.contact_purpose is None:
            missing.append("contact_purpose")
        return missing

    @computed_field
    @property
    def questionnaire_complete(self) -> bool:
        return not self.missing_required_fields


EXPERIENCE_ONLY_ID = "experience-only"


class StudentDocument(StrictModel):
    """Transient student JSON. It is returned to the caller and never persisted here."""

    schema_version: Literal["0.2"] = "0.2"
    resume: ResumeExtraction
    questionnaire: QuestionnaireInput
    selected_experience_fact_ids: list[str] = Field(default_factory=list, max_length=200)
    exploration_mode: bool = False
    resume_review_completed: bool = False

    @model_validator(mode="after")
    def validate_selected_experiences(self):
        facts_by_id = {fact.id: fact for fact in self.resume.facts}
        if len(facts_by_id) != len(self.resume.facts):
            raise ValueError("Resume fact IDs must be unique")
        if len(set(self.selected_experience_fact_ids)) != len(self.selected_experience_fact_ids):
            raise ValueError("Selected experience fact IDs must be unique")
        if self.exploration_mode and self.selected_experience_fact_ids:
            raise ValueError("Exploration mode cannot select experiences")
        for fact_id in self.selected_experience_fact_ids:
            fact = facts_by_id.get(fact_id)
            if fact is None or fact.kind != FactKind.EXPERIENCE or not fact.confirmed:
                raise ValueError("Selected experiences must reference confirmed experience facts")
        return self

    @computed_field
    @property
    def ready_for_matching(self) -> bool:
        has_matching_profile = self.exploration_mode or bool(self.selected_experience_fact_ids)
        return (
            self.resume_review_completed
            and self.questionnaire.questionnaire_complete
            and has_matching_profile
        )
