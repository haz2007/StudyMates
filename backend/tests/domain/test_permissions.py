"""The full permission matrix: every persona, every action, every kind of student."""

from dataclasses import replace
from datetime import date
from uuid import UUID, uuid4

import pytest

from app.domain.permissions import (
    ALL_GUARDIAN_PERMISSIONS,
    Action,
    CalendarFacts,
    GuardianAccess,
    GuardianLinkFacts,
    GuardianPermission,
    StudentFacts,
    TutoringFacts,
    age_on,
    can,
    is_minor,
)

TODAY = date(2026, 12, 1)
ADULT_BIRTH_DATE = date(2005, 3, 10)
MINOR_BIRTH_DATE = date(2012, 5, 5)

SELF = uuid4()
TUTOR = uuid4()
OTHER_TUTOR = uuid4()
PARENT_FULL = uuid4()
PARENT_LIMITED = uuid4()
PARENT_PENDING = uuid4()
PARENT_REVOKED = uuid4()
STRANGER = uuid4()

PERSONAS = {
    "self": SELF,
    "tutor": TUTOR,
    "parent_full": PARENT_FULL,
    "parent_limited": PARENT_LIMITED,
    "parent_pending": PARENT_PENDING,
    "parent_revoked": PARENT_REVOKED,
    "stranger": STRANGER,
}

STUDENT_ACTIONS = [
    Action.STUDENT_VIEW,
    Action.STUDENT_EDIT,
    Action.STUDENT_SCHEDULE,
    Action.STUDENT_HOMEWORK,
    Action.STUDENT_FINANCE,
    Action.STUDENT_FEEDBACK,
    Action.STUDENT_INVITE_GUARDIAN,
    Action.STUDENT_MANAGE_GUARDIANS,
]

LIMITED = frozenset({GuardianPermission.SCHEDULE, GuardianPermission.HOMEWORK})


def make_student(*, user_id: UUID | None, birth_date: date | None, consented: bool) -> StudentFacts:
    return StudentFacts(
        student_id=uuid4(),
        user_id=user_id,
        birth_date=birth_date,
        tutor_ids=frozenset({TUTOR, OTHER_TUTOR}),
        guardians=(
            GuardianAccess(PARENT_FULL, ALL_GUARDIAN_PERMISSIONS, consented=consented),
            GuardianAccess(PARENT_LIMITED, LIMITED, consented=consented),
            GuardianAccess(PARENT_PENDING, ALL_GUARDIAN_PERMISSIONS, consented=False),
            GuardianAccess(PARENT_REVOKED, ALL_GUARDIAN_PERMISSIONS, consented=True, active=False),
        ),
        today=TODAY,
    )


STUDENTS = {
    # Adult with an account who agreed to share data with two of the parents.
    "adult": make_student(user_id=SELF, birth_date=ADULT_BIRTH_DATE, consented=True),
    # Age unknown: treated as an adult, so guardians need consent.
    "unknown_age": make_student(user_id=SELF, birth_date=None, consented=True),
    # Minor with an account: parents need no consent.
    "minor": make_student(user_id=SELF, birth_date=MINOR_BIRTH_DATE, consented=False),
    # No account: managed by the parent with full access.
    "managed": make_student(user_id=None, birth_date=MINOR_BIRTH_DATE, consented=False),
}

A = Action
STUDY = {
    A.STUDENT_VIEW,
    A.STUDENT_SCHEDULE,
    A.STUDENT_HOMEWORK,
    A.STUDENT_FINANCE,
    A.STUDENT_FEEDBACK,
}
LIMITED_STUDY = {A.STUDENT_VIEW, A.STUDENT_SCHEDULE, A.STUDENT_HOMEWORK}
EVERYTHING = set(STUDENT_ACTIONS)
NOTHING: set[Action] = set()

ADULT_MATRIX = {
    "self": EVERYTHING,
    "tutor": STUDY | {A.STUDENT_INVITE_GUARDIAN},
    "parent_full": STUDY,
    "parent_limited": LIMITED_STUDY,
    "parent_pending": NOTHING,
    "parent_revoked": NOTHING,
    "stranger": NOTHING,
}

EXPECTED: dict[str, dict[str, set[Action]]] = {
    "adult": ADULT_MATRIX,
    "unknown_age": ADULT_MATRIX,
    "minor": {
        "self": EVERYTHING - {A.STUDENT_MANAGE_GUARDIANS},
        "tutor": STUDY | {A.STUDENT_INVITE_GUARDIAN},
        "parent_full": STUDY | {A.STUDENT_INVITE_GUARDIAN},
        "parent_limited": LIMITED_STUDY,
        # Consent is not needed for a minor, so the pending link already works.
        "parent_pending": STUDY | {A.STUDENT_INVITE_GUARDIAN},
        "parent_revoked": NOTHING,
        "stranger": NOTHING,
    },
    "managed": {
        "self": NOTHING,
        "tutor": STUDY | {A.STUDENT_INVITE_GUARDIAN},
        "parent_full": EVERYTHING,
        "parent_limited": LIMITED_STUDY,
        "parent_pending": EVERYTHING,
        "parent_revoked": NOTHING,
        "stranger": NOTHING,
    },
}

STUDENT_CASES = [
    pytest.param(student, persona, action, id=f"{student}-{persona}-{action.value}")
    for student in STUDENTS
    for persona in PERSONAS
    for action in STUDENT_ACTIONS
]


@pytest.mark.parametrize(("student", "persona", "action"), STUDENT_CASES)
def test_student_permission_matrix(student: str, persona: str, action: Action) -> None:
    expected = action in EXPECTED[student][persona]

    assert can(PERSONAS[persona], action, STUDENTS[student]) is expected


@pytest.mark.parametrize("student", STUDENTS)
@pytest.mark.parametrize("persona", PERSONAS)
def test_only_the_tutor_of_a_link_edits_its_terms(student: str, persona: str) -> None:
    tutoring = TutoringFacts(tutor_id=TUTOR, student=STUDENTS[student])

    assert can(PERSONAS[persona], Action.TUTORING_EDIT, tutoring) is (persona == "tutor")
    assert can(OTHER_TUTOR, Action.TUTORING_EDIT, tutoring) is False


@pytest.mark.parametrize("student", STUDENTS)
@pytest.mark.parametrize("persona", PERSONAS)
def test_only_the_tutor_of_a_link_searches_its_slots(student: str, persona: str) -> None:
    tutoring = TutoringFacts(tutor_id=TUTOR, student=STUDENTS[student])
    assert can(PERSONAS[persona], Action.TUTORING_SLOTS, tutoring) is (persona == "tutor")
    assert can(OTHER_TUTOR, Action.TUTORING_SLOTS, tutoring) is False


@pytest.mark.parametrize("student", STUDENTS)
@pytest.mark.parametrize("persona", PERSONAS)
def test_tutoring_is_visible_to_whoever_sees_the_student(student: str, persona: str) -> None:
    facts = STUDENTS[student]
    tutoring = TutoringFacts(tutor_id=TUTOR, student=facts)

    expected = persona == "tutor" or can(PERSONAS[persona], Action.STUDENT_VIEW, facts)
    assert can(PERSONAS[persona], Action.TUTORING_VIEW, tutoring) is expected


GUARDIAN_LINK_EXPECTED: dict[str, dict[Action, set[str]]] = {
    # The link belongs to parent_limited.
    "adult": {
        A.GUARDIAN_LINK_CONSENT: {"self"},
        A.GUARDIAN_LINK_EDIT: {"self"},
        A.GUARDIAN_LINK_REVOKE: {"self", "parent_limited"},
    },
    "unknown_age": {
        A.GUARDIAN_LINK_CONSENT: {"self"},
        A.GUARDIAN_LINK_EDIT: {"self"},
        A.GUARDIAN_LINK_REVOKE: {"self", "parent_limited"},
    },
    "minor": {
        A.GUARDIAN_LINK_CONSENT: set(),
        A.GUARDIAN_LINK_EDIT: set(),
        A.GUARDIAN_LINK_REVOKE: {"parent_limited"},
    },
    "managed": {
        A.GUARDIAN_LINK_CONSENT: set(),
        A.GUARDIAN_LINK_EDIT: {"parent_full", "parent_pending"},
        A.GUARDIAN_LINK_REVOKE: {"parent_full", "parent_pending", "parent_limited"},
    },
}

GUARDIAN_LINK_CASES = [
    pytest.param(student, persona, action, id=f"{student}-{persona}-{action.value}")
    for student, actions in GUARDIAN_LINK_EXPECTED.items()
    for action in actions
    for persona in PERSONAS
]


@pytest.mark.parametrize(("student", "persona", "action"), GUARDIAN_LINK_CASES)
def test_guardian_link_permission_matrix(student: str, persona: str, action: Action) -> None:
    link = GuardianLinkFacts(guardian_id=PARENT_LIMITED, student=STUDENTS[student])
    expected = persona in GUARDIAN_LINK_EXPECTED[student][action]

    assert can(PERSONAS[persona], action, link) is expected


def test_guardian_cannot_raise_own_permissions() -> None:
    link = GuardianLinkFacts(guardian_id=PARENT_FULL, student=STUDENTS["managed"])

    assert can(PARENT_FULL, Action.GUARDIAN_LINK_EDIT, link) is False
    assert can(PARENT_FULL, Action.GUARDIAN_LINK_REVOKE, link) is True


def managed_child(*guardians: GuardianAccess) -> StudentFacts:
    return StudentFacts(
        student_id=uuid4(),
        user_id=None,
        birth_date=MINOR_BIRTH_DATE,
        tutor_ids=frozenset({TUTOR}),
        guardians=guardians,
        today=TODAY,
    )


def test_last_manager_of_a_child_without_account_cannot_leave() -> None:
    child = managed_child(
        GuardianAccess(PARENT_FULL, ALL_GUARDIAN_PERMISSIONS, consented=False),
        GuardianAccess(PARENT_LIMITED, LIMITED, consented=False),
        # A revoked manager does not count.
        GuardianAccess(PARENT_REVOKED, ALL_GUARDIAN_PERMISSIONS, consented=False, active=False),
    )
    own_link = GuardianLinkFacts(guardian_id=PARENT_FULL, student=child)
    limited_link = GuardianLinkFacts(guardian_id=PARENT_LIMITED, student=child)

    assert child.manager_ids == {PARENT_FULL}
    assert can(PARENT_FULL, Action.GUARDIAN_LINK_REVOKE, own_link) is False
    # The others still come and go.
    assert can(PARENT_LIMITED, Action.GUARDIAN_LINK_REVOKE, limited_link) is True
    assert can(PARENT_FULL, Action.GUARDIAN_LINK_REVOKE, limited_link) is True


def test_one_of_two_managers_can_leave_or_remove_the_other() -> None:
    child = managed_child(
        GuardianAccess(PARENT_FULL, ALL_GUARDIAN_PERMISSIONS, consented=False),
        GuardianAccess(PARENT_PENDING, ALL_GUARDIAN_PERMISSIONS, consented=False),
    )
    first = GuardianLinkFacts(guardian_id=PARENT_FULL, student=child)
    second = GuardianLinkFacts(guardian_id=PARENT_PENDING, student=child)

    assert can(PARENT_FULL, Action.GUARDIAN_LINK_REVOKE, first) is True
    assert can(PARENT_FULL, Action.GUARDIAN_LINK_REVOKE, second) is True
    assert can(PARENT_PENDING, Action.GUARDIAN_LINK_REVOKE, first) is True


def test_students_with_an_account_have_no_managers() -> None:
    assert STUDENTS["minor"].manager_ids == frozenset()
    link = GuardianLinkFacts(guardian_id=PARENT_FULL, student=STUDENTS["minor"])
    # A parent of a minor with an account can always leave.
    assert can(PARENT_FULL, Action.GUARDIAN_LINK_REVOKE, link) is True


@pytest.mark.parametrize("action", [a for a in Action if a not in STUDENT_ACTIONS])
def test_actions_of_other_resources_are_denied_on_a_student(action: Action) -> None:
    assert can(SELF, action, STUDENTS["adult"]) is False


def test_student_actions_are_denied_on_a_link() -> None:
    link = GuardianLinkFacts(guardian_id=PARENT_LIMITED, student=STUDENTS["adult"])
    tutoring = TutoringFacts(tutor_id=TUTOR, student=STUDENTS["adult"])

    assert can(SELF, Action.STUDENT_VIEW, link) is False
    assert can(TUTOR, Action.STUDENT_VIEW, tutoring) is False


# Who sees and who changes a student's busy time (their calendar).
CALENDAR_MATRIX = {
    "adult": (
        {"self", "tutor", "parent_full", "parent_limited"},
        {"self"},
    ),
    "minor": (
        {"self", "tutor", "parent_full", "parent_limited", "parent_pending"},
        {"self"},
    ),
    # A child without an account: the parents in charge keep the timetable.
    "managed": (
        {"tutor", "parent_full", "parent_limited", "parent_pending"},
        {"parent_full", "parent_pending"},
    ),
}


@pytest.mark.parametrize("student", CALENDAR_MATRIX)
@pytest.mark.parametrize("persona", PERSONAS)
def test_calendar_of_a_student(student: str, persona: str) -> None:
    facts = STUDENTS[student]
    calendar = CalendarFacts(owner_user_id=facts.user_id, student=facts)
    viewers, managers = CALENDAR_MATRIX[student]
    user_id = PERSONAS[persona]

    assert can(user_id, Action.CALENDAR_VIEW, calendar) is (persona in viewers)
    assert can(user_id, Action.CALENDAR_MANAGE, calendar) is (persona in managers)


def test_calendar_of_a_tutor_is_private() -> None:
    calendar = CalendarFacts(owner_user_id=TUTOR)

    for persona, user_id in PERSONAS.items():
        expected = persona == "tutor"
        assert can(user_id, Action.CALENDAR_VIEW, calendar) is expected
        assert can(user_id, Action.CALENDAR_MANAGE, calendar) is expected


def test_parent_without_schedule_permission_does_not_see_the_calendar() -> None:
    child = managed_child(
        GuardianAccess(PARENT_FULL, ALL_GUARDIAN_PERMISSIONS, consented=False),
        GuardianAccess(PARENT_LIMITED, frozenset({GuardianPermission.HOMEWORK}), consented=False),
    )
    calendar = CalendarFacts(owner_user_id=None, student=child)

    assert can(PARENT_LIMITED, Action.CALENDAR_VIEW, calendar) is False
    assert can(PARENT_FULL, Action.CALENDAR_VIEW, calendar) is True


def test_turning_18_suspends_guardian_access_until_consent() -> None:
    student = make_student(user_id=SELF, birth_date=date(2008, 12, 1), consented=False)

    assert can(PARENT_FULL, Action.STUDENT_VIEW, student) is False
    day_before = replace(student, today=date(2026, 11, 30))
    assert can(PARENT_FULL, Action.STUDENT_VIEW, day_before) is True


@pytest.mark.parametrize(
    ("birth_date", "today", "age"),
    [
        (date(2008, 12, 2), date(2026, 12, 1), 17),
        (date(2008, 12, 1), date(2026, 12, 1), 18),
        (date(2008, 2, 29), date(2026, 2, 28), 17),
        (date(2008, 2, 29), date(2026, 3, 1), 18),
        (date(2008, 2, 29), date(2028, 2, 29), 20),
    ],
)
def test_age_on(birth_date: date, today: date, age: int) -> None:
    assert age_on(birth_date, today) == age


def test_unknown_age_is_not_minor() -> None:
    assert is_minor(None, TODAY) is False
    assert is_minor(MINOR_BIRTH_DATE, TODAY) is True
    assert is_minor(ADULT_BIRTH_DATE, TODAY) is False
