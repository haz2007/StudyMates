from uuid import UUID

from app.core.errors import ForbiddenError, NotFoundError
from app.domain.permissions import Action, Resource, can
from app.models import Role


def role_required(role: Role) -> ForbiddenError:
    return ForbiddenError("role_required", f"This requires the {role} role")


def require(
    actor_id: UUID, action: Action, resource: Resource, *, visible: bool, not_found: NotFoundError
) -> None:
    """403 if the user sees the resource but may not do this; 404 if they do not see it at all,
    so nobody can probe which ids exist."""
    if can(actor_id, action, resource):
        return
    if not visible:
        raise not_found
    raise ForbiddenError()
