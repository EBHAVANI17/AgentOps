"""Request/response shapes for decision models (Choice / Noul / Score)."""

from __future__ import annotations

from typing import Annotated, Any, Literal, Optional, Union

from pydantic import BaseModel, Field, field_validator, model_validator


class Criterion(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=500)


class ChoiceQuestion(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    type: Literal["choice"] = "choice"
    instructions: str = Field(min_length=1, max_length=4000)
    options: list[Criterion] = Field(min_length=2, max_length=32)


class NoulQuestion(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    type: Literal["noul"] = "noul"
    instructions: str = Field(min_length=1, max_length=4000)
    # Optional; default True/False criteria.
    options: list[Criterion] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def _default_binary(self) -> NoulQuestion:
        if not self.options:
            self.options = [
                Criterion(id="true", label="True"),
                Criterion(id="false", label="False"),
            ]
        return self


class ScoreQuestion(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    type: Literal["score"] = "score"
    instructions: str = Field(min_length=1, max_length=4000)
    levels: list[Criterion] = Field(min_length=2, max_length=16)
    # Numeric values aligned with levels (default 1..n).
    values: list[float] = Field(default_factory=list)

    @model_validator(mode="after")
    def _default_values(self) -> ScoreQuestion:
        if not self.values:
            self.values = [float(i + 1) for i in range(len(self.levels))]
        if len(self.values) != len(self.levels):
            raise ValueError("values length must match levels length")
        return self


Question = Annotated[
    Union[ChoiceQuestion, NoulQuestion, ScoreQuestion],
    Field(discriminator="type"),
]


class DecisionRequest(BaseModel):
    """Shared state + atomic questions (answered independently, article style)."""

    state: Any = Field(description="Shared input state: text, JSON object, or list")
    questions: list[Question] = Field(min_length=1, max_length=64)
    temperature: float = Field(default=1.0, ge=0.05, le=5.0)
    escalate_below: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="If set, answers with confidence below this are marked escalate=true",
    )
    provider: Optional[Literal["auto", "local", "llm"]] = Field(
        default="auto",
        description="local = heuristic; llm = chat model wrapper; auto picks llm when configured",
    )

    @field_validator("questions")
    @classmethod
    def _unique_ids(cls, questions: list[Question]) -> list[Question]:
        ids = [q.id for q in questions]
        if len(ids) != len(set(ids)):
            raise ValueError("question ids must be unique")
        return questions


class DecisionAnswer(BaseModel):
    id: str
    type: Literal["choice", "noul", "score"]
    # Choice / Score
    selected: Optional[str] = None
    probabilities: dict[str, float] = Field(default_factory=dict)
    confidence: float = Field(ge=0.0, le=1.0)
    # Noul
    p_true: Optional[float] = None
    # Score
    score: Optional[float] = None
    escalate: bool = False
    provider: str = "local"


class DecisionResponse(BaseModel):
    answers: list[DecisionAnswer]
    provider: str
    latency_ms: float
    notes: dict[str, Any] = Field(default_factory=dict)
