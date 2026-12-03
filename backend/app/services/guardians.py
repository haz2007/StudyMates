"""Consent, permissions and revocation of guardian (parent) links."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.domain.permissions import Action, GuardianLinkFacts, GuardianPermission, can
from app.models import GuardianLink, StudentProfile, User
from app.models.base import utcnow
from app.services import audit, students
from app.services.access import require


def link_not_found() -> NotFoundError:
    return NotFoundError("guardian_link_not_found", "Guardian link not found")


def last_guardian() -> ConflictError:
    return ConflictError(
        "last_guardian",
        "A child without an account needs at least one guardian with full access",
    )


async def _facts(
    session: AsyncSession, actor_id: UUID, link_id: UUID
) -> tuple[GuardianLink, StudentProfile, GuardianLinkFacts, bool]:
    link = await session.get(GuardianLink, link_id)
    if link is None:
        raise link_not_found()
    student = await students.load_student(session, link.student_id)
    assert student is not None
    facts = students.facts_for(student)
    # A parent waiting for consent sees their own request, but not the student.
    visible = actor_id == link.guardian_id or can(actor_id, Action.STUDENT_VIEW, facts)
    return link, student, GuardianLinkFacts(guardian_id=link.guardian_id, student=facts), visible


async def _load(
    session: AsyncSession, actor_id: UUID, link_id: UUID, action: Action
) -> tuple[GuardianLink, StudentProfile]:
    link, student, link_facts, visible = await _facts(session, actor_id, link_id)
    require(actor_id, action, link_facts, visible=visible, not_found=link_not_found())
    return link, student


def _ensure_active(link: GuardianLink) -> None:
    if not link.active:
        raise ConflictError("guardian_link_revoked", "This guardian link was revoked")


async def consent(session: AsyncSession, actor: User, link_id: UUID) -> StudentProfile:
    link, student = await _load(session, actor.id, link_id, Action.GUARDIAN_LINK_CONSENT)
    _ensure_active(link)
    if link.consented_at is None:
        link.consented_at = utcnow()
        audit.record(
            session,
            actor_id=actor.id,
            action="guardian_link.consented",
            entity_type="guardian_link",
            entity_id=link.id,
        )
        await session.commit()
    return student


async def update_permissions(
    session: AsyncSession, actor: User, link_id: UUID, permissions: frozenset[GuardianPermission]
) -> StudentProfile:
    link, student = await _load(session, actor.id, link_id, Action.GUARDIAN_LINK_EDIT)
    _ensure_active(link)
    link.set_permissions(permissions)
    audit.record(
        session,
        actor_id=actor.id,
        action="guardian_link.permissions_changed",
        entity_type="guardian_link",
        entity_id=link.id,
        on_behalf_of_student_id=student.id if student.user_id != actor.id else None,
        data={"permissions": sorted(permissions)},
    )
    await session.commit()
    return student


async def revoke(session: AsyncSession, actor: User, link_id: UUID) -> None:
    link, student, link_facts, visible = await _facts(session, actor.id, link_id)
    # Only the last manager themselves can hit this: anyone else who may remove a
    # manager is a manager too. Say why instead of a bare 403.
    if actor.id == link.guardian_id and link_facts.is_last_manager:
        raise last_guardian()
    require(
        actor.id,
        Action.GUARDIAN_LINK_REVOKE,
        link_facts,
        visible=visible,
        not_found=link_not_found(),
    )
    if not link.active:
        return
    link.revoked_at = utcnow()
    audit.record(
        session,
        actor_id=actor.id,
        action="guardian_link.revoked",
        entity_type="guardian_link",
        entity_id=link.id,
        data={"by_guardian": actor.id == link.guardian_id, "student_id": str(student.id)},
    )
    await session.commit()
