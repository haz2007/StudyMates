"""Scheduling rules in the API: one schema per kind, told apart by `kind`."""

from datetime import date, time
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    Field,
    StringConstraints,
    TypeAdapter,
    model_validator,
)

from app.domain import rules as domain
from app.models import SchedulingRule

MAX_RULES = 20
MAX_MINUTES = 300

Minutes = Annotated[int, Field(ge=0, le=MAX_MINUTES)]
Weekday = Annotated[int, Field(ge=0, le=6, description="0 is Monday")]
Weekdays = Annotated[
    list[Weekday],
    Field(max_length=7),
    AfterValidator(lambda days: sorted(set(days))),
]
SpanTitle = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


class DayWindowIn(BaseModel):
    weekday: Weekday
    start: time
    end: time = Field(description="00:00 means midnight at the end of the day")

    @model_validator(mode="after")
    def check_times(self) -> Self:
        if self.end != domain.MIDNIGHT and self.end <= self.start:
            raise ValueError("A window must end after it starts")
        return self


class DateSpanIn(BaseModel):
    start: date
    end: date
    title: SpanTitle = ""

    @model_validator(mode="after")
    def check_dates(self) -> Self:
        if self.end < self.start:
            raise ValueError("A date span cannot end before it starts")
        return self


class PlaceMinutesIn(BaseModel):
    place_id: UUID
    minutes: Minutes


class _Rule(BaseModel):
    id: UUID | None = Field(default=None, description="Send an existing rule's id to keep it")
    hard: bool = Field(default=True, description="Hard rules close time, soft ones lower a slot")
    weight: int = Field(default=1, ge=1, le=10, description="The cost of breaking a soft rule")

    def params(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude={"id", "kind", "hard", "weight"})


class WorkingHoursRule(_Rule):
    kind: Literal["working_hours"]
    windows: list[DayWindowIn] = Field(max_length=21)

    def to_domain(self) -> domain.RuleParams:
        return domain.WorkingHours(
            tuple(domain.DayWindow(w.weekday, w.start, w.end) for w in self.windows)
        )


class DaysOffRule(_Rule):
    kind: Literal["days_off"]
    weekdays: Weekdays = Field(default_factory=list)
    dates: list[DateSpanIn] = Field(default_factory=list, max_length=30)

    def to_domain(self) -> domain.RuleParams:
        return domain.DaysOff(
            frozenset(self.weekdays),
            tuple(domain.DateSpan(span.start, span.end, span.title) for span in self.dates),
        )


class _PerPlaceRule(_Rule):
    minutes: Minutes
    places: list[PlaceMinutesIn] = Field(default_factory=list, max_length=50)
    classes: domain.ClassFilter = Field(
        default=domain.ClassFilter.ANY,
        description="Which busy blocks the rule follows: all, in-person or online ones",
    )

    def _places(self) -> tuple[domain.PlaceMinutes, ...]:
        return tuple(domain.PlaceMinutes(item.place_id, item.minutes) for item in self.places)


class BufferRule(_PerPlaceRule):
    """After a busy block: time to rest or get home before a lesson."""

    kind: Literal["buffer"]

    def to_domain(self) -> domain.RuleParams:
        return domain.Buffer(self.minutes, self._places(), self.classes)


class TravelRule(_PerPlaceRule):
    """Time to get to a busy block and away from it; not between online class and lesson."""

    kind: Literal["travel"]

    def to_domain(self) -> domain.RuleParams:
        return domain.Travel(self.minutes, self._places(), self.classes)


class OnlineOnlyRule(_Rule):
    kind: Literal["online_only"]
    weekdays: Weekdays

    def to_domain(self) -> domain.RuleParams:
        return domain.OnlineOnly(frozenset(self.weekdays))


class DailyLimitRule(_Rule):
    kind: Literal["daily_limit"]
    max_lessons: int = Field(ge=1, le=20)

    def to_domain(self) -> domain.RuleParams:
        return domain.DailyLimit(self.max_lessons)


class MinBreakRule(_Rule):
    kind: Literal["min_break"]
    minutes: int = Field(ge=5, le=240)

    def to_domain(self) -> domain.RuleParams:
        return domain.MinBreak(self.minutes)


RuleIn = Annotated[
    WorkingHoursRule
    | DaysOffRule
    | BufferRule
    | TravelRule
    | OnlineOnlyRule
    | DailyLimitRule
    | MinBreakRule,
    Field(discriminator="kind"),
]
_RULE = TypeAdapter(RuleIn)


class RulesIn(BaseModel):
    rules: list[RuleIn] = Field(max_length=MAX_RULES)

    @model_validator(mode="after")
    def unique_ids(self) -> Self:
        ids = [rule.id for rule in self.rules if rule.id is not None]
        if len(ids) != len(set(ids)):
            raise ValueError("Rule ids must be unique")
        return self


def rule_of(row: SchedulingRule) -> RuleIn:
    """A stored rule as the API shows it."""
    data = {
        **row.params,
        "id": row.id,
        "kind": row.kind.value,
        "hard": row.hard,
        "weight": row.weight,
    }
    return _RULE.validate_python(data)


def to_domain(rule: RuleIn, rule_id: str) -> domain.Rule:
    return domain.Rule(rule_id, rule.to_domain(), hard=rule.hard, weight=rule.weight)


def place_ids(rule: RuleIn) -> list[UUID]:
    """Places a rule names: they must belong to the same calendar."""
    if isinstance(rule, BufferRule | TravelRule):
        return [item.place_id for item in rule.places]
    return []
