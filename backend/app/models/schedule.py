"""Busy time: places, schedule sources and the busy blocks expanded from them.

A calendar belongs to a person: an account (`user_id`: a tutor, or a student with an
account) or a child without an account (`student_id`, managed by parents). Exactly one of
the two is set. Sources are a weekly class template or an iCalendar feed (a link or an
uploaded file); syncing a source rewrites its `BusyBlock` rows over a rolling horizon.
"""

import uuid
from datetime import date, datetime, time
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column, relationship

from app.domain.schedule import WeekParity
from app.models.base import Base
from app.models.tutoring import str_enum


class SourceKind(StrEnum):
    TEMPLATE = "template"
    ICS_URL = "ics_url"
    ICS_FILE = "ics_file"
    MANUAL = "manual"
    """One-off busy time typed in by hand («к врачу во вторник»): one per calendar."""


class CalendarOwned:
    """`user_id` or `student_id`: whose calendar the row belongs to."""

    @declared_attr
    def user_id(cls) -> Mapped[uuid.UUID | None]:
        return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)

    @declared_attr
    def student_id(cls) -> Mapped[uuid.UUID | None]:
        return mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), index=True)


def one_owner() -> CheckConstraint:
    return CheckConstraint("num_nonnulls(user_id, student_id) = 1", name="one_owner")


class Place(CalendarOwned, Base):
    """A university building, a dormitory, home. Travel times between places come in stage 3."""

    __tablename__ = "places"
    __table_args__ = (one_owner(),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ScheduleSource(CalendarOwned, Base):
    __tablename__ = "schedule_sources"
    __table_args__ = (
        one_owner(),
        CheckConstraint(
            "kind <> 'template' OR (term_start IS NOT NULL AND term_end IS NOT NULL"
            " AND parity_anchor IS NOT NULL AND term_end >= term_start)",
            name="template_term",
        ),
        CheckConstraint("kind <> 'ics_url' OR ics_url IS NOT NULL", name="ics_url_set"),
        CheckConstraint("kind <> 'ics_file' OR ics_content IS NOT NULL", name="ics_file_set"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    kind: Mapped[SourceKind] = mapped_column(str_enum(SourceKind, "source_kind"))
    name: Mapped[str] = mapped_column(String(100))
    timezone: Mapped[str] = mapped_column(String(64))
    """Wall-clock times of the template and floating ICS times are in this zone."""
    default_place_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("places.id", ondelete="SET NULL")
    )

    # Weekly template.
    term_start: Mapped[date | None]
    term_end: Mapped[date | None]
    parity_anchor: Mapped[date | None]

    # iCalendar feed. The last content is kept to re-expand it when the horizon moves.
    ics_url: Mapped[str | None] = mapped_column(String(2000))
    ics_content: Mapped[str | None] = mapped_column(Text)
    etag: Mapped[str | None] = mapped_column(String(200))
    last_modified: Mapped[str | None] = mapped_column(String(100))

    last_attempt_at: Mapped[datetime | None]
    last_synced_at: Mapped[datetime | None]
    last_sync_error: Mapped[str | None] = mapped_column(String(64))
    last_sync_changes: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    """Counts from the last successful sync: added, updated, removed, skipped, truncated."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    entries: Mapped[list["TemplateEntry"]] = relationship(
        back_populates="source",
        lazy="raise",
        cascade="all, delete-orphan",
        order_by="(TemplateEntry.weekday, TemplateEntry.starts_at)",
    )
    breaks: Mapped[list["ScheduleBreak"]] = relationship(
        back_populates="source",
        lazy="raise",
        cascade="all, delete-orphan",
        order_by="ScheduleBreak.start_date",
    )


class TemplateEntry(Base):
    """A class in the weekly template: weekday, wall-clock time, every/odd/even week."""

    __tablename__ = "schedule_template_entries"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint("ends_at > starts_at", name="ends_after_start"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("schedule_sources.id", ondelete="CASCADE"), index=True
    )
    weekday: Mapped[int] = mapped_column(SmallInteger)
    starts_at: Mapped[time]
    ends_at: Mapped[time]
    weeks: Mapped[WeekParity] = mapped_column(str_enum(WeekParity, "week_parity"))
    title: Mapped[str] = mapped_column(String(200))
    place_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("places.id", ondelete="SET NULL"))
    online: Mapped[bool] = mapped_column(default=False, server_default=false())

    source: Mapped[ScheduleSource] = relationship(back_populates="entries", lazy="raise")


class ScheduleBreak(Base):
    """Days without classes inside the term: holidays, exam session. Both ends included."""

    __tablename__ = "schedule_breaks"
    __table_args__ = (CheckConstraint("end_date >= start_date", name="end_after_start"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("schedule_sources.id", ondelete="CASCADE"), index=True
    )
    start_date: Mapped[date]
    end_date: Mapped[date]
    title: Mapped[str] = mapped_column(String(100))

    source: Mapped[ScheduleSource] = relationship(back_populates="breaks", lazy="raise")


class BusyBlock(Base):
    """One busy period, expanded from a source. `occurrence_key` survives re-syncs."""

    __tablename__ = "busy_blocks"
    __table_args__ = (
        UniqueConstraint("source_id", "occurrence_key", name="uq_busy_blocks_source_occurrence"),
        CheckConstraint("ends_at > starts_at", name="ends_after_start"),
        Index("ix_busy_blocks_source_starts_at", "source_id", "starts_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("schedule_sources.id", ondelete="CASCADE")
    )
    occurrence_key: Mapped[str] = mapped_column(String(300))
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    title: Mapped[str] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(300))
    place_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("places.id", ondelete="SET NULL"))
    online: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
