"""Scheduling rules of a calendar: working hours, buffers, days off, limits.

Parameters differ by kind and live in JSONB; they are validated by the API schemas
(app/schemas/rules.py) on the way in and parsed into domain rules on the way out.
Places named in the parameters are not foreign keys: a deleted place is simply ignored,
and the rule falls back to its default minutes.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, SmallInteger, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.rules import RuleKind
from app.models.base import Base
from app.models.schedule import CalendarOwned, one_owner
from app.models.tutoring import str_enum


class SchedulingRule(CalendarOwned, Base):
    __tablename__ = "scheduling_rules"
    __table_args__ = (
        one_owner(),
        CheckConstraint("weight BETWEEN 1 AND 10", name="weight_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    kind: Mapped[RuleKind] = mapped_column(str_enum(RuleKind, "rule_kind"))
    hard: Mapped[bool] = mapped_column(default=True)
    weight: Mapped[int] = mapped_column(SmallInteger, default=1)
    """What breaking a soft rule costs a slot."""
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    position: Mapped[int] = mapped_column(SmallInteger, default=0)
    """Order in the editor."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
