from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


def record(
    session: AsyncSession,
    *,
    actor_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: UUID | str,
    on_behalf_of_student_id: UUID | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    """Add an audit entry; it is saved in the same transaction as the change it describes."""
    session.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            on_behalf_of_student_id=on_behalf_of_student_id,
            data=data or {},
        )
    )
