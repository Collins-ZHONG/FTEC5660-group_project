"""HTTP request contracts for the student input routes."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FactUpdate(StrictRequest):
    id: str = Field(min_length=1, max_length=128)
    text: str = Field(max_length=5000)
    location: str | None = Field(default=None, max_length=6000)
    confirmed: bool


class ProfileUpdateRequest(StrictRequest):
    facts: list[FactUpdate] = Field(max_length=200)


class QuestionUpdate(StrictRequest):
    id: str = Field(min_length=1, max_length=128)
    text: str = Field(min_length=1, max_length=2000)
    detail: str = Field(default="", max_length=4000)


class QuestionnaireUpdateRequest(StrictRequest):
    questions: list[QuestionUpdate] = Field(default_factory=list, max_length=3)
    rawAnswers: str | None = Field(default=None, min_length=1, max_length=12000)
    factIds: list[str] = Field(default_factory=list, max_length=200)
    experienceOnly: bool = False
    goal: Literal["PhD", "MPhil", "RA"] | None = None
    explore: bool = False
    methods: str | None = Field(default=None, max_length=2000)
    exclusions: str | None = Field(default=None, max_length=2000)
    deepseek_consent: bool = False
