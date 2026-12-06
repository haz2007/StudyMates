"""Who may do what with a student's data.

Services load the facts about a student (tutors, guardians, age) into plain dataclasses and
ask `can(user_id, action, resource)`. Nothing here touches the database, so the whole
permission matrix is covered by fast unit tests (tests/domain/test_permissions.py).

Rules in short:
- the student (if they have an account) and their tutors can do everything with the
  student's study data;
- a guardian (parent) acts only within the permissions of their link: schedule, homework,
  finance, feedback;
- a student who is an adult and has an account decides which guardians see their data:
  a guardian link gives access only after the student's consent;
- a student without an account is managed by guardians with full access, and at least
  one of them must stay: the last manager cannot leave;
- a calendar (busy time) is seen by whoever may see the student's schedule, and changed
  only by its owner or, for a child without an account, by the parents in charge.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from uuid import UUID

ADULT_AGE = 18


class Action(StrEnum):
    STUDENT_VIEW = "student.view"
    STUDENT_EDIT = "student.edit"
    STUDENT_SCHEDULE = "student.schedule"
    STUDENT_HOMEWORK = "student.homework"
    STUDENT_FINANCE = "student.finance"
    STUDENT_FEEDBACK = "student.feedback"
    STUDENT_INVITE_GUARDIAN = "student.invite_guardian"
    STUDENT_MANAGE_GUARDIANS = "student.manage_guardians"

    TUTORING_VIEW = "tutoring.view"
    TUTORING_EDIT = "tutoring.edit"
    TUTORING_SLOTS = "tutoring.slots"

    GUARDIAN_LINK_CONSENT = "guardian_link.consent"
    GUARDIAN_LINK_EDIT = "guardian_link.edit"
    GUARDIAN_LINK_REVOKE = "guardian_link.revoke"

    CALENDAR_VIEW = "calendar.view"
    CALENDAR_MANAGE = "calendar.manage"

    LESSON_VIEW = "lesson.view"
    LESSON_BOOK = "lesson.book"
    """Book, reschedule and cancel lessons of a tutoring."""
    LESSON_CONFIRM = "lesson.confirm"


STUDENT_ACTIONS = tuple(action for action in Action if action.value.startswith("student."))
GUARDIAN_LINK_ACTIONS = tuple(
    action for action in Action if action.value.startswith("guardian_link.")
)
CALENDAR_ACTIONS = tuple(action for action in Action if action.value.startswith("calendar."))


class GuardianPermission(StrEnum):
    SCHEDULE = "schedule"
    HOMEWORK = "homework"
    FINANCE = "finance"
    FEEDBACK = "feedback"


ALL_GUARDIAN_PERMISSIONS = frozenset(GuardianPermission)

_GUARDIAN_PERMISSION_FOR_ACTION = {
    Action.STUDENT_SCHEDULE: GuardianPermission.SCHEDULE,
    Action.STUDENT_HOMEWORK: GuardianPermission.HOMEWORK,
    Action.STUDENT_FINANCE: GuardianPermission.FINANCE,
    Action.STUDENT_FEEDBACK: GuardianPermission.FEEDBACK,
}


def age_on(birth_date: date, today: date) -> int:
    years = today.year - birth_date.year
    if (today.month, today.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


def is_minor(birth_date: date | None, today: date) -> bool:
    """Unknown age counts as adult: then a guardian needs the student's consent."""
    return birth_date is not None and age_on(birth_date, today) < ADULT_AGE


@dataclass(frozen=True)
class GuardianAccess:
    guardian_id: UUID
    permissions: frozenset[GuardianPermission]
    consented: bool
    active: bool = True

    @property
    def has_full_access(self) -> bool:
        return self.permissions == ALL_GUARDIAN_PERMISSIONS


@dataclass(frozen=True)
class StudentFacts:
    student_id: UUID
    user_id: UUID | None
    """None: the student has no account and is managed by guardians."""
    birth_date: date | None
    tutor_ids: frozenset[UUID]
    guardians: tuple[GuardianAccess, ...]
    today: date

    @property
    def has_account(self) -> bool:
        return self.user_id is not None

    @property
    def needs_guardian_consent(self) -> bool:
        """An adult with an account decides which guardians see their data."""
        return self.has_account and not is_minor(self.birth_date, self.today)

    def guardian_link_grants_access(self, link: GuardianAccess) -> bool:
        return link.active and (link.consented or not self.needs_guardian_consent)

    @property
    def manager_ids(self) -> frozenset[UUID]:
        """Guardians in charge of a student without an account: those with full access."""
        if self.has_account:
            return frozenset()
        return frozenset(
            link.guardian_id
            for link in self.guardians
            if link.has_full_access and self.guardian_link_grants_access(link)
        )

    def effective_guardian(self, user_id: UUID) -> GuardianAccess | None:
        """The user's guardian link if it currently gives access to the student."""
        for link in self.guardians:
            if link.guardian_id == user_id and self.guardian_link_grants_access(link):
                return link
        return None


@dataclass(frozen=True)
class TutoringFacts:
    """A tutor-student link (subject, price, duration)."""

    tutor_id: UUID
    student: StudentFacts


@dataclass(frozen=True)
class GuardianLinkFacts:
    guardian_id: UUID
    student: StudentFacts

    @property
    def is_last_manager(self) -> bool:
        """Removing this link would leave a student without an account with nobody in charge."""
        return self.student.manager_ids == {self.guardian_id}


@dataclass(frozen=True)
class CalendarFacts:
    """Whose busy time this is.

    A tutor's calendar has only `owner_user_id`. A student's calendar has `student` too;
    for a child without an account `owner_user_id` is None.
    """

    owner_user_id: UUID | None
    student: StudentFacts | None = None


Resource = StudentFacts | TutoringFacts | GuardianLinkFacts | CalendarFacts


def can(user_id: UUID, action: Action, resource: Resource) -> bool:
    """Deny by default: an action that does not apply to the resource is not allowed."""
    match resource:
        case StudentFacts():
            return _can_on_student(user_id, action, resource)
        case TutoringFacts():
            return _can_on_tutoring(user_id, action, resource)
        case GuardianLinkFacts():
            return _can_on_guardian_link(user_id, action, resource)
        case CalendarFacts():
            return _can_on_calendar(user_id, action, resource)


def _can_on_student(user_id: UUID, action: Action, student: StudentFacts) -> bool:
    is_self = student.user_id == user_id
    is_tutor = user_id in student.tutor_ids
    guardian = student.effective_guardian(user_id)
    # A guardian with full access manages a student who has no account.
    is_manager = user_id in student.manager_ids

    match action:
        case Action.STUDENT_VIEW:
            return is_self or is_tutor or guardian is not None
        case (
            Action.STUDENT_SCHEDULE
            | Action.STUDENT_HOMEWORK
            | Action.STUDENT_FINANCE
            | Action.STUDENT_FEEDBACK
        ):
            permission = _GUARDIAN_PERMISSION_FOR_ACTION[action]
            return (
                is_self or is_tutor or (guardian is not None and permission in guardian.permissions)
            )
        case Action.STUDENT_EDIT:
            return is_self or is_manager
        case Action.STUDENT_INVITE_GUARDIAN:
            # Parents of a minor may invite the other parent; an adult student decides alone.
            parent_may_invite = (
                guardian is not None
                and guardian.has_full_access
                and not student.needs_guardian_consent
            )
            return is_self or is_tutor or parent_may_invite
        case Action.STUDENT_MANAGE_GUARDIANS:
            return (is_self and student.needs_guardian_consent) or is_manager
        case _:
            return False


def _can_on_tutoring(user_id: UUID, action: Action, tutoring: TutoringFacts) -> bool:
    match action:
        case Action.TUTORING_VIEW:
            return user_id == tutoring.tutor_id or can(
                user_id, Action.STUDENT_VIEW, tutoring.student
            )
        case Action.TUTORING_EDIT:
            return user_id == tutoring.tutor_id
        case Action.LESSON_VIEW | Action.LESSON_BOOK:
            return user_id == tutoring.tutor_id or _student_side(user_id, tutoring.student)
        case Action.LESSON_CONFIRM:
            return user_id == tutoring.tutor_id
        case Action.TUTORING_SLOTS:
            # The tutor sees the student's timetable anyway. Students and parents get slots
            # when they book lessons, without the tutor's own busy time.
            return user_id == tutoring.tutor_id
        case _:
            return False


def _can_on_guardian_link(user_id: UUID, action: Action, link: GuardianLinkFacts) -> bool:
    student = link.student
    manages_guardians = can(user_id, Action.STUDENT_MANAGE_GUARDIANS, student)
    match action:
        case Action.GUARDIAN_LINK_CONSENT:
            return student.user_id == user_id and student.needs_guardian_consent
        case Action.GUARDIAN_LINK_EDIT:
            # Nobody raises their own permissions.
            return manages_guardians and user_id != link.guardian_id
        case Action.GUARDIAN_LINK_REVOKE:
            # A guardian can leave and the student (or a managing parent) can remove them,
            # but a child without an account is never left without a manager.
            if link.is_last_manager:
                return False
            return user_id == link.guardian_id or manages_guardians
        case _:
            return False


def _can_on_calendar(user_id: UUID, action: Action, calendar: CalendarFacts) -> bool:
    is_owner = calendar.owner_user_id is not None and calendar.owner_user_id == user_id
    student = calendar.student
    match action:
        case Action.CALENDAR_VIEW:
            return is_owner or (
                student is not None and can(user_id, Action.STUDENT_SCHEDULE, student)
            )
        case Action.CALENDAR_MANAGE:
            # Parents change the timetable only of a child who has no account of their own.
            return is_owner or (
                student is not None and not student.has_account and user_id in student.manager_ids
            )
        case _:
            return False


def _student_side(user_id: UUID, student: StudentFacts) -> bool:
    """The student, or a parent who sees the student's schedule: they book lessons."""
    if student.user_id == user_id:
        return True
    guardian = student.effective_guardian(user_id)
    return guardian is not None and GuardianPermission.SCHEDULE in guardian.permissions
