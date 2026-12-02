from datetime import UTC, date, datetime
from functools import lru_cache
from typing import Annotated
from zoneinfo import available_timezones

from pydantic import AfterValidator, Field, StringConstraints

OLDEST_BIRTH_DATE = date(1900, 1, 1)


@lru_cache
def _timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def _check_timezone(value: str) -> str:
    if value not in _timezones():
        raise ValueError("Unknown IANA time zone")
    return value


def _check_birth_date(value: date) -> date:
    if not OLDEST_BIRTH_DATE <= value <= datetime.now(UTC).date():
        raise ValueError("Birth date must be in the past")
    return value


FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
Token = Annotated[str, StringConstraints(min_length=16, max_length=128)]
TimeZoneName = Annotated[str, AfterValidator(_check_timezone)]
BirthDate = Annotated[date, AfterValidator(_check_birth_date)]
Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
# Money is always an integer number of kopecks; up to 100 000 ₽ per lesson.
PriceKopecks = Annotated[int, Field(ge=0, le=10_000_000)]
DurationMinutes = Annotated[int, Field(ge=15, le=600)]
