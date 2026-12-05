import { CalendarDays } from "lucide-react";
import { Link } from "react-router";

import type { StudentDetail } from "@/api/types";
import { Button } from "@/components/ui/button";
import { TabCount, Tabs, type Tab } from "@/components/ui/tabs";
import { allows } from "@/lib/permissions";

import { EditStudentCard } from "./EditStudentCard";
import { GuardiansCard } from "./GuardiansCard";
import { InviteGuardianCard } from "./InviteGuardianCard";
import { TutoringsCard } from "./TutoringsCard";

/**
 * One student as the current user sees them. What is shown and which buttons appear
 * follows `allowed_actions` from the API, so the rules live only on the backend.
 */
export function StudentOverview({
  student,
  isSelf,
  extraTabs = [],
}: {
  student: StudentDetail;
  isSelf: boolean;
  /** More tabs after the student's own: the student's cabinet adds invitations. */
  extraTabs?: Tab[];
}) {
  const can = (action: StudentDetail["allowed_actions"][number]) =>
    allows(student.allowed_actions, action);
  const showGuardians =
    isSelf || student.guardians.length > 0 || can("student.manage_guardians");
  const inviteGuardian = can("student.invite_guardian");

  const tabs: Tab[] = [
    {
      id: "tutors",
      label: isSelf ? "Репетиторы" : "Занятия",
      content: <TutoringsCard student={student} isSelf={isSelf} />,
    },
  ];
  if (showGuardians || inviteGuardian) {
    tabs.push({
      id: "parents",
      label: "Родители",
      badge: <TabCount value={student.guardians.length} />,
      content: (
        <>
          {showGuardians ? (
            <GuardiansCard student={student} isSelf={isSelf} />
          ) : null}
          {inviteGuardian ? (
            <InviteGuardianCard student={student} isSelf={isSelf} />
          ) : null}
        </>
      ),
    });
  }
  if (can("student.edit") && !student.has_account) {
    tabs.push({
      id: "profile",
      label: "Профиль",
      content: <EditStudentCard student={student} />,
    });
  }

  return (
    <>
      {can("student.schedule") ? (
        <Button asChild variant="outline" className="self-start">
          <Link
            to={
              isSelf ? "/app/schedule" : `/app/students/${student.id}/schedule`
            }
          >
            <CalendarDays aria-hidden="true" />
            {isSelf ? "Моё расписание" : "Расписание ученика"}
          </Link>
        </Button>
      ) : null}
      <Tabs label={student.full_name} tabs={[...tabs, ...extraTabs]} />
    </>
  );
}
