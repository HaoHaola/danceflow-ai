from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from ..schemas import ActivityResult, NonBlankText


class CoachRequirements(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dance_style: Annotated[NonBlankText, StringConstraints(max_length=64)] | None = None
    goal: Annotated[NonBlankText, StringConstraints(max_length=200)] | None = None
    level: Literal["beginner", "intermediate", "advanced"] | None = None
    start_date: date | None = Field(default=None, ge=date(1000, 1, 1), le=date(9999, 12, 25))
    sessions_per_week: int | None = Field(default=None, strict=True, ge=1, le=7)
    minutes_per_session: int | None = Field(default=None, strict=True, gt=0, le=2147483647)


class CoachActivity(BaseModel):
    activity_id: NonBlankText
    name: NonBlankText
    minutes: int = Field(strict=True, gt=0)
    instructions: list[NonBlankText] = Field(min_length=1)
    success_criteria: list[NonBlankText] = Field(min_length=1)
    source_chunk_ids: list[NonBlankText]


class CoachSession(BaseModel):
    scheduled_date: date | None
    focus: Annotated[NonBlankText, StringConstraints(max_length=120)]
    duration_minutes: int = Field(strict=True, gt=0)
    activities: list[CoachActivity] = Field(min_length=1)


class CoachDraft(BaseModel):
    title: Annotated[NonBlankText, StringConstraints(max_length=120)]
    rationale: Annotated[NonBlankText, StringConstraints(max_length=4000)]
    sessions: list[CoachSession] = Field(min_length=1, max_length=7)

    @model_validator(mode="after")
    def check_activities(self):
        for session in self.sessions:
            if sum(item.minutes for item in session.activities) != session.duration_minutes:
                raise ValueError("Activity minutes must add up to session duration.")
            ids = {item.activity_id for item in session.activities}
            if len(ids) != len(session.activities):
                raise ValueError("Activity IDs must be unique within each session.")
        return self

    def check_requirements(self, requirements: CoachRequirements, sources: set[str]) -> None:
        if len(self.sessions) != requirements.sessions_per_week:
            raise ValueError("Wrong session count.")
        start = requirements.start_date
        assert start is not None
        end = start + timedelta(days=6)
        for session in self.sessions:
            if session.duration_minutes > requirements.minutes_per_session:
                raise ValueError("Session exceeds available minutes.")
            if session.scheduled_date and not start <= session.scheduled_date <= end:
                raise ValueError("Scheduled date is outside the seven-day plan.")
            if any(not sources.issuperset(item.source_chunk_ids) for item in session.activities):
                raise ValueError("Unknown evidence chunk ID.")


RequirementField = Literal[
    "dance_style", "goal", "level", "start_date", "sessions_per_week", "minutes_per_session"
]


class CoachExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    update: CoachRequirements
    ambiguous: list[RequirementField]
    plan_requested: bool = False

    @model_validator(mode="after")
    def only_explicit_values(self):
        values = self.update.model_dump(exclude_unset=True)
        if any(value is None for value in values.values()) or values.keys() & set(self.ambiguous):
            raise ValueError("Proposed updates must be explicit and unambiguous.")
        return self


class RecordUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: int | None = Field(default=None, strict=True, gt=0, le=2147483647)
    performed_on: date | None = Field(default=None, ge=date(1000, 1, 1))
    actual_minutes: int | None = Field(default=None, strict=True, gt=0, le=1440)
    activity_results: list[ActivityResult] | None = None
    perceived_difficulty: int | None = Field(default=None, strict=True, ge=1, le=5)
    feedback: NonBlankText | None = Field(default=None, max_length=4000)


class RecordExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    update: RecordUpdate
    ambiguous: list[Literal[
        "session_id", "performed_on", "actual_minutes", "activity_results", "perceived_difficulty", "feedback"
    ]]

    @model_validator(mode="after")
    def disallow_ambiguous_updates(self):
        if self.update.model_fields_set & set(self.ambiguous):
            raise ValueError("An ambiguous field must not be updated.")
        return self
